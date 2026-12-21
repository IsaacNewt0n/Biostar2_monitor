# BioStar 2 Monitor

Python darbvirsmas lietotne BioStar 2 ierīču un piekļuves notikumu apskatei. Mērķa versija ir BioStar 2.9.10. Saskarne ir latviešu valodā.

## Palaišana Windows

Atver PowerShell projekta mapē, kur ir `main.py`. Izmanto Python 3.10 vai jaunāku.

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe main.py
```

1. Lai apskatītu saskarni ar parauga datiem, izvēlies **Demonstrācija**.
2. Lai pieslēgtos, ievadi BioStar **servera** HTTPS adresi, piemēram, `https://biostar.example`. Ja serveris izmanto citu portu, pievieno to adresei.
3. Ievadi BioStar konta lietotājvārdu un paroli. Kontam vajadzīgas ierīču un notikumu skatīšanas tiesības.
4. Ja servera sertifikātu izdevis uzņēmuma iekšējais CA, izvēlies uzticamu CA ķēdi PEM formātā. Adresei jāsakrīt ar sertifikātā norādīto. Lai atiestatītu izvēli, atkārtoti atver sertifikāta dialogu un atcel to.

Parole un sesijas identifikators netiek ierakstīti failos. Žurnāls ielādē līdz 200 jaunākajiem notikumiem no pēdējām 24 stundām, rāda laiku datora laika joslā un saglabā BioStar notikuma kodu. Kamēr savienojums ir aktīvs, Monitor pieprasa jaunus datus ik pēc 5 sekundēm. Poga **Atvienot** iztīra vietējo sesiju un pārskatu.

## Savienojuma tests bez sertifikāta pārbaudes

Atver lietotni kā parasti. Pieslēgšanās panelī atzīmē **Tests bez sertifikāta pārbaudes**, ievadi testa servera HTTPS adresi un spied **Pieslēgties**.

Šajā režīmā HTTPS savienojums izlaiž sertifikāta un servera nosaukuma pārbaudi. Izmanto to tikai ar testa serveri un testa kontu. Kamēr režīms ir ieslēgts, tas redzams loga virsrakstā. Lai atjaunotu sertifikāta pārbaudi, atvienojies un noņem atzīmi.

## Kartes ID notikumu žurnālā

Kolonnā **Kartes ID** redzama vērtība no konkrētā notikuma, ja serveris atgriež `card_id`. Programma saglabā kartes numura sākuma nulles, ja API to atgriež kā tekstu. Simbols **—** nozīmē, ka notikumā kartes ID nav pieejams. No lietotāja piesaistīto karšu saraksta vien nevar noteikt, kura karte tika izmantota. Suprema ierīču SDK dokumentācijā norādīts, ka veiksmīgai autentifikācijai ierīce var atgriezt tikai lietotāja ID.

Demonstrācijas režīmā vienam lietotājam pirmajās divās rindās redzami parauga karšu ID `00042000` un `00042001`. Trešajā rindā redzams **—**, jo notikumam kartes ID nav pieejams. Uz sava BioStar 2.9.10 servera secīgi pieliec abas vienam testa lietotājam piešķirtās kartes pie viena lasītāja un nospied **Atjaunot**. Salīdzini abu notikumu `card_id` no `/api/events/search` ar tabulā redzamo. Ja lauka nav vai tas ir tukšs, tabulā jābūt **—**. Demonstrācijas dati neapstiprina konkrētā servera atbildes formātu.

[Suprema ierīču SDK žurnāla dokumentācija](https://docs.supremainc.com/en/developer/biostar_sdk/log_management_api/)

## Durvju vadība

Pēc pieslēgšanās vai demonstrācijas palaišanas nospied **Durvis…**. Ievadi durvju ID vai nosaukuma daļu un izvēlies durvis no saraksta.

- **Atbloķēt** nosūta BioStar durvju atvēršanas komandu. **Bloķēt** nosūta slēdzenes bloķēšanas komandu. Fiziski atvērtu vai aizvērtu vērtni rāda atsevišķs sensora statuss.
- **Dzēst trauksmi** nosūta izvēlēto durvju trauksmes dzēšanas komandu.
- **Durvju sensors** rāda atvērtu vai aizvērtu stāvokli, ja API atgriež atpazītu `sensor_status` vērtību. Ja datu nav vai formāts nav atpazīts, redzams **nav datu**.

Komandu veikšanai BioStar kontam vajag attiecīgās durvju vadības tiesības. Demonstrācija izmanto parauga durvis un komandas apstrādā lokāli. Reālās komandas un sensora lauka formāts jāpārbauda konkrētajā BioStar 2.9.10 serverī.

## Apsardzes pārskats

Ar pogu **Apsardze…** atver atsevišķu logu. Tajā redzamas izvēlētās durvis un pēdējais zināmais sensora stāvoklis. Monitor izmanto durvju saraksta `sensor_status`, ja BioStar atgriež atpazītu vērtību, un citādi rāda pēdējo saņemto atvēršanas vai aizvēršanas notikumu. Durvīm bez sensora datiem redzams **Nav datu**.

Ar **Neatļautas atvēršanas vēsture…** atver BioStar notikumu vēsturi par pēdējām 24 stundām, 7 vai 30 dienām. Tabulā redzams vietējais laiks, durvis, durvju ID un notikuma veids. Tajā saglabājas BioStar reģistrētie neatļautas atvēršanas un tās trauksmes ieraksti arī pēc durvju aizvēršanas vai trauksmes atiestatīšanas. Ar **Atjaunot** ielādē jaunākos notikumus. Ar **Ielādēt vēl** apskati vecākus ierakstus izvēlētajā periodā. Meklēšana pēc durvju nosaukuma vai ID darbojas ielādētajos ierakstos.

Ar **Izvēlēties durvis…** meklē pēc nosaukuma vai ID un atzīmē uzraugāmās durvis. Iezīmējot rindu, vari norādīt atrašanās vietu, izvēlēties paziņojumu veidus un iestatīt **Atvērtu durvju aizturi** no 30 līdz 60 sekundēm. Noklusējums ir 45 sekundes. Nospied **Lietot**, lai apstiprinātu. Iestatījumi ir spēkā līdz atvienošanās brīdim.

Katrai durvij var mainīt **Sirēnas izeja** vērtību. Noklusējums ir `OUT1`. Monitor rāda šo apzīmējumu tabulā un trauksmes paziņojumā. Fiziskās izejas piesaisti, darbību un aizturi iestata BioStar.

Monitor sāk atskaiti no atvēršanas notikuma laika vai no brīža, kad pirmoreiz konstatē atvērtu sensoru bez atvēršanas notikuma. Kolonnā **Taimeris** redzamas atlikušās sekundes un iestatītā aizture. Ja durvis termiņā paliek atvērtas, Monitor pievieno trauksmi **Pārāk ilgi atvērtas**. Ja BioStar par šīm pašām durvīm jau ziņojis par ilgstošu atvēršanu, Monitor rāda vienu šāda veida trauksmi. **Neatļauta atvēršana** parādās, kad Monitor saņem attiecīgo BioStar notikumu.

Jauna trauksme izceļ skaitītāju ar īsu animāciju un parāda paziņojumu ar laiku, durvju ID, nosaukumu un norādīto atrašanās vietu. Logā redzami līdz trīs jaunākajiem neapstiprinātajiem paziņojumiem. **Apstiprināt** tos noņem no Monitor ekrāna. Ar **Trauksmes skaņa** vari pārslēgt sistēmas skaņas signālu. Ja apsardzes logs ir aizvērts vai minimizēts, Monitor to parāda automātiski, tiklīdz saņem jaunu trauksmi, kurai ieslēgti paziņojumi.

Kad BioStar reģistrē pilnīgu durvju aizvēršanu, Monitor automātiski noņem šo durvju aktīvās trauksmes un paziņojumus. Sākotnējie notikumi paliek BioStar žurnālā.

Lai manuāli atiestatītu trauksmi, izvēlies vienu durvju rindu apsardzes logā un nospied **Atiestatīt trauksmi…**. Kad BioStar pieņem komandu, Monitor noņem šo durvju aktīvās trauksmes un atjauno notikumus. Pēc atiestatīšanas automātiskais Monitor taimeris sāks jaunu atskaiti nākamajā atvēršanas reizē. Fiziskās sirēnas darbība ir atkarīga no BioStar un kontroliera konfigurācijas.

Ja manuālā atiestatīšana apklusina fizisko sirēnu, sadaļā **Izvēlēties durvis…** šīm durvīm atzīmē **Atiestatīt trauksmi BioStar pēc aizvēršanas**. Ja Monitor ir konstatējis piespiedu vai ilgstošu atvēršanu un pēc tam saņem signālu par aizvēršanos, tas nosūta šo pašu BioStar komandu attiecīgajām durvīm. Kļūmes gadījumā Monitor mēģina vēl divās datu atjaunošanas reizēs, kamēr pēdējais zināmais sensora stāvoklis ir aizvērts. Katrai durvij šī opcija sākotnēji ir izslēgta.

Demonstrācijā izvēlies aizvērtās **Noliktavas** durvis un nospied **Atvērt**, lai pārbaudītu atskaiti. Nospied **Aizvērt** pirms termiņa, lai pārbaudītu atskaites atcelšanu, vai pēc termiņa, lai pārbaudītu trauksmes noņemšanu. **Atvērt piespiedu kārtā** rada tūlītēju simulētu BioStar trauksmes notikumu. Durvju vadības dialogā periodiskā atjaunošana ir apturēta līdz dialoga aizvēršanai.

Lai pārbaudītu sirēnas automātiku demonstrācijā, ieslēdz Noliktavai automātisko atiestatīšanu, atver durvis piespiedu kārtā un aizver tās. Blakus vadības pogām stāvoklis mainās no **Sirēna skan** uz **Sirēna klusa**, kad BioStar demonstrācijas klients pieņem atiestatīšanas komandu.

### Fiziskā sirēna BioStar 2.9.10

1. BioStar durvju konfigurācijā piesaisti fizisko durvju sensoru. Sadaļā **Alarm** pievieno darbības **Forced Open** un **Held Open** un iestati **Held Open Time**. Izmanto to pašu aizturi kā Monitor, ja abiem jābrīdina pēc viena sliekšņa.
2. Katrai darbībai izvēlies DM‑20 vai CS‑40, pie kura pieslēgta sirēnas vadības izeja. Ja vadība pieejama pie **Relay**, pārbaudi sarakstā attiecīgo **Output 1**. Suprema ierīču SDK DM‑20 un CS‑40 izejas vada ar **Relay** darbību. Abu ierīču SDK kartējumā ražotāja numurētajai **OUTPUT 1** spailei atbilst `relayIndex = 5`. **Relay 1** apzīmē citu spaili. Ja Rosslare AY‑12K pieslēgts kā Wiegand lasītājs, identificē to durvju konfigurācijā kā lasītāju.
3. Iestati darbības apturēšanas nosacījumu **Door Closed**, ja tas pieejams izvēlētajai darbībai, un pārbaudi uz testa durvīm piespiedu atvēršanu, aiztures pārsniegšanu, aizvēršanu un manuālo atiestatīšanu.

`BS2_RunAction` ir Suprema ierīču SDK funkcija. Monitor izmanto BioStar 2 Local API. Ieslēdzot automātisko atiestatīšanu, Monitor pēc aizvēršanas pieprasa dzēst durvju trauksmi. Kontroliera konfigurācija nosaka, vai šī komanda apklusina fizisko sirēnu. Konkrētā 2.9.10 servera portu izvēlni, sensora statusa formātu un sirēnas darbību pārbauda ar pieslēgtām iekārtām.

[Suprema notikumu kodu dokumentācija](https://docs.supremainc.com/en/developer/biostar_sdk/log_management_api/)

[Suprema BioStar 2.9.10 durvju trauksmju piemērs](https://github.com/supremainc/biostar2-docs/blob/main/i18n/en/docusaurus-plugin-content-docs/current/update/2910/how-to-use-cs20.mdx#L421-L432) · [DM‑20 un CS‑40 izeju kartējums un apturēšanas nosacījumi](https://docs.supremainc.com/en/developer/biostar_sdk/configuration_api/#bs2action) · [BS2_RunAction](https://docs.supremainc.com/en/developer/biostar_sdk/bs2_runaction/)

## Faili

| Fails | Uzdevums |
| --- | --- |
| `main.py` | Programmas palaišana |
| `biostar/api.py` | HTTPS, autentifikācija un BioStar Local API |
| `biostar/window.py` | Pieslēgšanās forma, paneļi, tabulas un animācijas |
| `biostar/jobs.py` | API izsaukumi fona pavedienā |
| `biostar/theme.py` | Saskarnes vizuālais stils |
| `biostar/demo.py` | Bezsaistes parauga dati |

[Suprema BioStar 2 API dokumentācija](https://bs2api.biostar2.com/)
