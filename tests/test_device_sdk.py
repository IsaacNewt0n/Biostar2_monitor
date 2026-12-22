import ctypes as c
import unittest
from threading import Event
from unittest.mock import Mock, patch

from biostar.api import BioStarError
from biostar.demo import DemoClient
from biostar.device_sdk import Action, DeviceSDK, relay_action, target_for
from biostar.ports import Port, read_ports


class DeviceSDKTest(unittest.TestCase):
    def setUp(self):
        self.client = DemoClient()
        self.catalog = read_ports(self.client, Event(), strict=True)
        self.port = Port("11002", "RLY", 1)
        self.target = target_for(self.catalog, self.port)

    def test_controller_module_and_finite_signal(self):
        self.assertEqual(self.target.controller, 11001)
        self.assertEqual(c.sizeof(Action), 32)
        for key, kind, expected in (("11001", "RLY", 1), ("11002", "RLY", 1), ("11002", "OUT", 5)):
            action = relay_action(target_for(self.catalog, Port(key, kind, 1)))
            self.assertEqual((action.deviceID, action.type), (int(key), 6))
            self.assertEqual(action.payload.relay.relayIndex, expected)
            signal = action.payload.relay.signal
            self.assertEqual((signal.count, signal.onDuration, signal.offDuration), (1, 1200, 0))

    def test_reject_lock_offline_partial_and_missing_parent(self):
        for port in (Port("11002", "RLY", 0), Port("11003", "RLY", 1), Port("11002", "OUT", 0)):
            with self.assertRaises(BioStarError):
                target_for(self.catalog, port)
        self.catalog.partial["11001"] = "missing"
        with self.assertRaises(BioStarError):
            target_for(self.catalog, self.port)
        self.catalog.partial.clear()
        self.catalog.parents.clear()
        with self.assertRaises(BioStarError):
            target_for(self.catalog, self.port)

    def test_incomplete_configuration_fails_closed(self):
        self.client.doors["3"].pop("trigger_actions")
        with self.assertRaises(BioStarError):
            read_ports(self.client, Event(), strict=True)

    @patch("biostar.device_sdk.c.CDLL")
    def test_id_mismatch_action_error_and_cleanup(self, dll):
        lib = dll.return_value
        lib.BS2_AllocateContext.return_value = 123
        lib.BS2_Initialize.return_value = 0

        def connect(ctx, ip, port, result):
            result._obj.value = 11001
            return 0

        lib.BS2_ConnectDeviceViaIP.side_effect = connect
        sdk = DeviceSDK()
        with self.assertRaises(BioStarError):
            sdk.connect(__file__, 11002, "192.0.2.1")
        lib.BS2_DisconnectDevice.assert_called_once_with(123, 11001)
        lib.BS2_RunAction.assert_not_called()
        sdk.connect(__file__, 11001, "192.0.2.1")
        lib.BS2_RunAction = Mock(return_value=-12)
        with self.assertRaisesRegex(BioStarError, "RunAction.*-12"):
            sdk.pulse(self.target)
        ctx, controller, action = lib.BS2_RunAction.call_args.args
        self.assertEqual((ctx, controller, action._obj.deviceID), (123, 11001, 11002))
        sdk.close()
        sdk.close()
        lib.BS2_ReleaseContext.assert_called_once_with(123)
