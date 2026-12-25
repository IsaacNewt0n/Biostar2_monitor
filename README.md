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

Parole un sesijas identifikators netiek ierakstīti failos. Žurnāls ielādē līdz 200 jaunākajiem notikumiem no pēdējām 24 stundām, rāda laiku datora laika joslā un saglabā BioStar notikuma kodu. Kamēr savienojums ir aktīvs, Monitor fonā pieprasa jaunus datus reizi sekundē bez ielādes animācijas. Ja iepriekšējais pieprasījums vēl turpinās, nākamo ciklu izlaiž. Poga **Atvienot** iztīra vietējo sesiju un pārskatu.

## Piekļuves pārskats

**Ātrā atlase.** Nospied skaitītāju **Tiešsaistē**, lai skatītu savienotās ierīces, vai **Trauksmes / incidenti**, lai redzētu aktīvās trauksmes un vēl neapstiprinātās piespiedu atvēršanas. Apsardzes skaitītājs **Atvērtas durvis** atlasa atvērtās durvis. **Uzraudzītās durvis** atjauno visu uzraugāmo durvju skatu. Skaitītāji notīra iepriekšējo meklējumu, nemainot uzraudzību. Ierīču cilnē var kombinēt savienojuma statusa filtru, Wiegand atlasi un meklēšanu. Abos logos **Ctrl+F** pārvieto kursoru uz meklēšanas lauku. Ja atlase ir tukša, spied **Notīrīt filtrus**.

Pēc pieslēgšanās forma pazūd. Augšā redzams ierīču skaits, tiešsaistē esošās ierīces, ielādēto notikumu skaits un uzraugāmo durvju aktīvo trauksmju un neapstiprināto incidentu kopskaits. Vienām durvīm vienlaikus var būt divas trauksmes. Poga **Apsardze…** atver durvju pārskatu.

- Cilnē **Notikumu žurnāls** meklē pēc lietotāja, kartes ID, ierīces, durvīm, nosaukuma vai koda. Filtrs **Durvju trauksmes** rāda piespiedu un ilgstošas atvēršanas notikumus ielādētajās rindās. Piekļuves atteikums ir atsevišķs autentifikācijas notikums.
- Cilnē **Ierīces** meklē pēc nosaukuma, ID vai statusa. Ierīču un durvju sarakstus Monitor pieprasa pa lapām. Ja serveris atkārto ID vai priekšlaicīgi pārtrauc sarakstu, Monitor brīdina par kļūdu.
- **Daļēji dati** nozīmē, ka vismaz viens saraksts nav atjaunots. Iepriekš ielādētās rindas paliek redzamas. Novieto kursoru virs paziņojuma loga apakšā, lai lasītu kļūdas. Ierīču saraksta kļūme neaptur notikumu apstrādi. Ja nav atjaunots žurnāls, Monitor saglabā pēdējās trauksmes un līdz nākamajai veiksmīgai ielādei aptur taimeru pārbaudi un automātisko atiestatīšanu.

## Kontrolieri un moduļi

Atver cilni **Kontrolieri un moduļi**. Izvērs bultiņu pie kontroliera un pēc tam pie moduļa. Ierīces rindā redzams ID, savienojums un pieslēgvietu skaits. Vispirms redzamas spailes ar zināmu lietojumu. Demonstrācijā meklē `11002 OUT1`, lai atrastu Darbnīcas sirēnu. Meklē arī pēc durvju nosaukuma, sensora vai releja.

Koks izmanto BioStar sarakstu datus un sesijā pārbaudītās piesaistes. Saikni nosaka pēc `parent_device_id` un `slave_devices`. Ja saikne nav zināma, ierīce redzama atsevišķi. **Nav zināmas piesaistes** nenozīmē, ka spaile fiziski ir brīva. Sirēnas rinda rāda Monitor iestatījumu. Šajā cilnē var tikai skatīt datus.

### Wiegand lasītāji

Cilnēs **Ierīces** un **Kontrolieri un moduļi** atzīmē **Tikai Wiegand**. Skaitlis iekavās rāda atpazīto lasītāju kopskaitu. Ierīču kokā paliek redzami arī tiem piesaistītie kontrolieri un moduļi. Demonstrācijā pie Darbnīcas DM‑20 redzami divi lasītāji. Novieto kursoru virs nosaukuma kokā vai kolonnas **Modelis un pieslēgums** ierīču sarakstā, lai apskatītu atpazīšanas pamatojumu.

Monitor automātiski salīdzina ierīču sarakstu, moduļu apakšierīces un durvju konfigurāciju. Vienu lasītāju rāda vienreiz, arī ja vienā sarakstā tā 32 bitu ID ir negatīvs un otrā tas pats ID ir bez zīmes. Salīdzināšana notiek lokāli. Papildu pieprasījumi lasītājiem nav vajadzīgi.

- **Ieeja** un **Izeja** atbilst durvju laukiem `entry_device_id` un `exit_device_id`. Virzienu nevar noteikt tikai pēc porta numura.
- Ja BioStar dod Wiegand porta numuru, tam ir priekšroka. **Pēc ID** ir pieņēmums, kura pamatā ir novērotā abu DM‑20 lasītāju ID sakritība ar modulim piešķirto ID. Monitor izmanto šo pazīmi tikai tad, ja atbilstošais DM‑20 ir sarakstā, ir papildu pazīme un BioStar nenorāda citu moduli. Tā nav garantēta visu BioStar versiju numerācija.
- **Pēc nosaukuma** nozīmē, ka informācija nolasīta no nosaukuma, piemēram, `(S) Vārti IN 0` vai `(S) Vārti OUT1`. Ja trūkst datu, ports vai virziens var palikt nezināms.
- Wiegand lasītāja W1 un kontroliera OUT1 ir atšķirīgas pieslēgvietas. Lasītājus nevar izvēlēties sirēnas vadībai. Wiegand atpazīšana pati par sevi nenosaka lasītāja ražotāju un precīzu modeli.

[Suprema DM‑20 specifikācija](https://github.com/supremainc/docs/blob/b912d13003b4547c45a8293c1290f691ad51d34c/static/specs/dm20_specs.json) · [BioStar 2 izlaiduma piezīmes par Wiegand lasītājiem ar negatīvu ID](https://github.com/supremainc/biostar2-docs/blob/e4ec414e4577d72295726deed5238420db46e3b4/i18n/en/docusaurus-plugin-content-docs/current/revision/2912.mdx#L103)

## Savienojuma tests bez sertifikāta pārbaudes

Atver lietotni kā parasti. Pieslēgšanās panelī atzīmē **Tests bez sertifikāta pārbaudes**, ievadi testa servera HTTPS adresi un spied **Pieslēgties**.

Šajā režīmā HTTPS savienojums izlaiž sertifikāta un servera nosaukuma pārbaudi. Izmanto to tikai ar testa serveri un testa kontu. Kamēr režīms ir ieslēgts, tas redzams loga virsrakstā. Lai atjaunotu sertifikāta pārbaudi, atvienojies un noņem atzīmi.

## Kartes ID notikumu žurnālā

Kolonnā **Kartes ID** redzama vērtība no konkrētā notikuma, ja serveris atgriež `card_id`. Programma saglabā kartes numura sākuma nulles, ja API to atgriež kā tekstu. Simbols **—** nozīmē, ka notikumā kartes ID nav pieejams. No lietotāja piesaistīto karšu saraksta vien nevar noteikt, kura karte tika izmantota. Suprema ierīču SDK dokumentācijā norādīts, ka veiksmīgai autentifikācijai ierīce var atgriezt tikai lietotāja ID.

Demonstrācijā izvēlies filtru **Autentifikācija**. Pirmajās divās rindās vienam lietotājam redzami parauga karšu ID `00042000` un `00042001`. Trešajā rindā redzams **—**, jo notikumam kartes ID nav pieejams. Uz sava BioStar 2.9.10 servera secīgi pieliec abas vienam testa lietotājam piešķirtās kartes pie viena lasītāja un nospied **Atjaunot**. Salīdzini abu notikumu `card_id` no `/api/events/search` ar tabulā redzamo. Ja lauka nav vai tas ir tukšs, tabulā jābūt **—**. Demonstrācijas dati neapstiprina konkrētā servera atbildes formātu.

[Suprema ierīču SDK žurnāla dokumentācija](https://docs.supremainc.com/en/developer/biostar_sdk/log_management_api/)

## Durvju vadība

Pēc pieslēgšanās vai demonstrācijas palaišanas nospied **Durvis…**. Ievadi durvju ID vai nosaukuma daļu un izvēlies durvis no saraksta.

- **Atbloķēt** nosūta BioStar durvju atvēršanas komandu. **Bloķēt** nosūta slēdzenes bloķēšanas komandu. Fiziski atvērtu vai aizvērtu vērtni rāda atsevišķs sensora statuss.
- **Dzēst trauksmi** nosūta izvēlēto durvju trauksmes dzēšanas komandu.
- **Durvju sensors** rāda atvērtu vai aizvērtu stāvokli, ja API atgriež atpazītu `sensor_status` vērtību. Ja datu nav vai formāts nav atpazīts, redzams **nav datu**.

Komandu veikšanai BioStar kontam vajag attiecīgās durvju vadības tiesības. Demonstrācija izmanto parauga durvis un komandas apstrādā lokāli. Reālās komandas un sensora lauka formāts jāpārbauda konkrētajā BioStar 2.9.10 serverī.

## Apsardzes pārskats

**Katras sesijas sākumā uzraudzībai nav atlasītas nevienas durvis.** Atver **Apsardze… → Izvēlēties durvis…**, atzīmē vajadzīgās durvis un spied **Lietot**. Poga **Atzīmēt redzamās** izvēlas tikai pašreiz redzamās durvis. Ja BioStar sarakstā vēlāk parādās jaunas durvis, tās jāpievieno atsevišķi. Kamēr atlase ir tukša, Monitor nerāda apsardzes brīdinājumus. Notikumu žurnāls joprojām darbojas.

Ar pogu **Apsardze…** atver atsevišķu logu. Tajā redzamas izvēlētās durvis un pēdējais zināmais sensora stāvoklis. Monitor izmanto durvju saraksta `sensor_status`, ja BioStar atgriež atpazītu vērtību, un citādi rāda pēdējo saņemto atvēršanas vai aizvēršanas notikumu. Ja stāvokli nosaka pēc pēdējā notikuma, kolonnā **Sensors** redzama piezīme **žurnāls**. Ja tiešais sensora nolasījums vairs nav pieejams un nav jauna atvēršanas vai aizvēršanas notikuma, rādījumu atzīmē kā **veci dati**. Monitor šādu rādījumu neizmanto taimera trauksmei vai automātiskai atiestatīšanai. Durvīm bez stāvokļa datiem redzams **Nav datu**.

Ar stāvokļa filtru vai meklēšanu pēc nosaukuma, vietas un ID vari sašaurināt tabulu. Filtri nemaina uzraugāmo durvju sarakstu. Skaitītāji un paziņojumi ietver arī filtrā paslēptās durvis. Lai mainītu uzraudzību, izmanto **Izvēlēties durvis…**.

Ar **Neatļautas atvēršanas vēsture…** atver BioStar notikumu vēsturi par pēdējām 24 stundām, 7 vai 30 dienām. Tabulā redzams vietējais laiks, durvis, durvju ID un notikuma veids. Tajā saglabājas BioStar reģistrētie neatļautas atvēršanas un tās trauksmes ieraksti arī pēc durvju aizvēršanas vai trauksmes atiestatīšanas. Ar **Atjaunot** ielādē jaunākos notikumus. Ar **Ielādēt vēl** apskati vecākus ierakstus izvēlētajā periodā. Meklēšana pēc durvju nosaukuma vai ID darbojas ielādētajos ierakstos.

Ar **Izvēlēties durvis…** meklē pēc nosaukuma vai ID un atzīmē uzraugāmās durvis. Iezīmējot rindu, vari norādīt atrašanās vietu, izvēlēties paziņojumu veidus un iestatīt **Monitor aizturi** no 30 līdz 60 sekundēm. Noklusējums ir 45 sekundes. Nospied **Lietot**, lai apstiprinātu. Iestatījumi ir spēkā līdz atvienošanās brīdim.

Monitor sāk atskaiti no atvēršanas notikuma laika vai no brīža, kad pirmoreiz konstatē atvērtu sensoru bez atvēršanas notikuma. Kolonnā **Taimeris** redzamas atlikušās sekundes un iestatītā aizture. Ja durvis termiņā paliek atvērtas, Monitor pievieno trauksmi **Pārāk ilgi atvērtas**. Ja BioStar par šīm pašām durvīm jau ziņojis par ilgstošu atvēršanu, Monitor rāda vienu šāda veida trauksmi. **Neatļauta atvēršana** parādās, kad Monitor saņem attiecīgo BioStar notikumu.

Jauna trauksme izceļ skaitītāju ar krāsu un parāda paziņojumu ar laiku, durvju ID, nosaukumu un norādīto atrašanās vietu. Joslā redzami ne vairāk kā trīs jaunākie paziņojumi. **Paslēpt** aizver joslu. Incidenti paliek tabulā. Ar **Trauksmes skaņa** vari pārslēgt sistēmas skaņas signālu. Ja apsardzes logs ir aizvērts vai minimizēts, Monitor to parāda automātiski, tiklīdz saņem jaunu trauksmi, kurai ieslēgti paziņojumi.

Abus trauksmju veidus var filtrēt atsevišķi. Ja tie nostrādā reizē, tabulā ir aizpildītas abas kolonnas.

- **Pārāk ilgi atvērtas** pazūd, tiklīdz Monitor saņem ziņu, ka durvis ir aizvērtas.
- **Piespiedu atvēršana** pēc aizvēršanas vai trauksmes atiestatīšanas pāriet uz **Jāapstiprina**. Nospied šo skaitītāju, izvēlies durvju rindu un spied **Apstiprināt incidentu**. Poga kļūst pieejama pēc piespiedu atvēršanas trauksmes beigām. Apstiprināšana darbojas tikai Monitor, nesūta komandu sirēnai un neietekmē ilgstošas atvēršanas trauksmi.

Katrām uzraugāmajām durvīm Monitor līdz atvienošanās brīdim rāda pēdējo neapstiprināto incidentu. Sākotnējie ieraksti paliek BioStar žurnālā. Ja ieslēgta automātiskā atiestatīšana, Monitor var pieprasīt sirēnas apklusināšanu jau pēc aizvēršanas, negaidot apsarga apstiprinājumu.

Lai manuāli atiestatītu trauksmi, izvēlies vienu durvju rindu apsardzes logā un nospied **Atiestatīt trauksmi…**. Kad BioStar pieņem komandu, Monitor noņem šo durvju aktīvās trauksmes un atjauno notikumus. Pēc atiestatīšanas automātiskais Monitor taimeris sāks jaunu atskaiti nākamajā atvēršanas reizē. Fiziskās sirēnas darbība ir atkarīga no BioStar un kontroliera konfigurācijas.

Ja manuālā atiestatīšana apklusina fizisko sirēnu, sadaļā **Izvēlēties durvis…** šīm durvīm atzīmē **Atiestatīt trauksmi BioStar pēc aizvēršanas**. Šī opcija sākotnēji ir izslēgta. Pēc BioStar ziņojuma par piespiedu vai ilgstošu atvēršanu Monitor nosūta atiestatīšanas komandu, kad durvis aizveras. Ja nostrādājis tikai Monitor taimeris, aizvēršana noņem vietējo trauksmi un aptur SDK impulsu atjaunošanu bez BioStar atiestatīšanas pieprasījuma.

Ja sākotnējais pieprasījums saņem **HTTP 400. Request is not supported**, Monitor vienreiz izmēģina [Suprema BioStar X dokumentēto DoorCollection formātu](https://github.com/supremainc/docs/blob/b912d13003b4547c45a8293c1290f691ad51d34c/static/specs/bsxapi-postman-collection.json#L9730-L9807) tikai izvēlētajām durvīm. Tā pieejamība BioStar 2.9.10 nav apstiprināta. Nepieciešama viena atbildes rinda ar to pašu durvju ID un kodu 0. Ja arī šī forma neizdodas, Monitor rāda kļūdu un aptur mēģinājumus šai aizvēršanai. Sākotnējā pieprasījuma īslaicīgu tīkla kļūmju gadījumā Monitor mēģina vēl līdz divām reizēm, kamēr durvis ir aizvērtas.

Demonstrācijā pievieno **Noliktavu** uzraudzībai, izvēlies tās rindu un nospied **Atvērt**, lai pārbaudītu atskaiti. Nospied **Aizvērt** pirms termiņa, lai pārbaudītu atskaites atcelšanu, vai pēc termiņa, lai pārbaudītu trauksmes noņemšanu. **Atvērt piespiedu kārtā** rada tūlītēju simulētu BioStar trauksmes notikumu. Kamēr atvērts durvju vadības dialogs, apsardzes taimeri un datu atjaunošana turpinās. Monitor izpilda durvju komandas un pārskata pieprasījumus secīgi. Ja komandas apstiprināšanas laikā sākas atjaunošana, dialogs paziņo, ka komanda nav nosūtīta.

Lai pārbaudītu sirēnas automātiku demonstrācijā, ieslēdz Noliktavai automātisko atiestatīšanu, atver durvis piespiedu kārtā un aizver tās. Blakus vadības pogām stāvoklis mainās no **Sirēna skan** uz **Sirēna klusa**, kad BioStar demonstrācijas klients pieņem atiestatīšanas komandu.

### Sirēnas vadība ar Suprema Device SDK (eksperimentāla)

**Pēc noklusējuma izslēgta.** Šī iespēja izmanto tiešu SDK savienojumu ar CS‑40. G‑SDK Gateway nav vajadzīgs. BioStar Local API turpina piegādāt durvju datus. SDK komandas neizmanto BioStar konta sesiju. Lieto tikai ar atļauju vadīt attiecīgo iekārtu un uzticamā kontrolieru tīklā.

Pirms pieslēgšanas pārbaudi ar sistēmas uzturētāju, vai kontrolieris, programmaparatūra un savienojuma režīms pieļauj paralēlu SDK un BioStar savienojumu. Papildu savienojums var traucēt BioStar darbībai. Vispirms pārbaudi uz izolēta testa stenda. Ja paralēls savienojums nav atbalstīts, izmanto BioStar **Door → Alarm**. Nemaini kontroliera drošības iestatījumus.

1. Lieto 64 bitu Python un [Suprema Download Center](https://download.supremainc.com/download-center/pages/login.asp) pieejamo **BioStar 2 Device SDK** x64 ar `BS2_RunAction` (no SDK 2.8.1). Saglabā ražotāja bibliotēku un tās atkarības kopā. Instalācijas failu ZIP nesatur. Izvēlies tikai ražotāja uzticamu bibliotēku, jo tā tiek izpildīta Monitor procesā.
2. Pieslēdzies ar TLS sertifikāta pārbaudi. Sadaļā **Apsardze → Izvēlēties durvis…** izvēlies brīvu, tikai sirēnai paredzētu CS‑40 vai tā DM‑20 spaili un spied **Lietot**. Pārbaudi arī zonas un fizisko pieslēgumu. Vienu spaili nedrīkst izmantot vienlaikus slēdzenei vai citām darbībām.
3. Iezīmē aizvērtās durvis un spied **SDK sirēna…**. Izvēlies SDK DLL, ievadi CS‑40 IPv4 adresi un vajadzības gadījumā portu, piemēram, `192.0.2.1:51211`. Pārbaudi ID un apstiprini. Ieslēgšana pati par sevi nerada impulsu. Katras durvis aktivizē atsevišķi uz šo sesiju.
4. Pārbaudi piespiedu atvēršanu un ilgstošu atvēršanu atsevišķi. Pēc jaunas atvēršanas, kamēr sensors rāda atvērtas durvis un ir aktīva trauksme, katra veiksmīga datu ielāde ļauj nosūtīt vienu 1,2 s impulsu. Pie lēnas datu ielādes vai atkarībā no ierīces impulsi var skanēt ar pārtraukumiem. SDK apstiprinājums neapliecina fizisku pārslēgšanos.
5. Aizvēršana, sekmīga manuāla atiestatīšana vai **Apturēt SDK** pārtrauc impulsu atjaunošanu. Jau pieņemtais impulss beidzas pats. Savienojuma kļūmes, novecojušu datu vai konflikta gadījumā pārbaudi SDK statusu un atkārtoti ieslēdz vadību. Pie nepilnīgiem slēdzeņu vai darbību datiem ieslēgšanu var bloķēt. Monitor neizmanto durvju atbloķēšanu sirēnas vadībai.

**Demonstrācija.** Pievieno Darbnīcu uzraudzībai, aizver tās durvis, izvēlies DM‑20 #11002 brīvo RLY1 un ieslēdz **SDK sirēna…**. Izmanto **Atvērt piespiedu kārtā**, pēc tam **Aizvērt**. Vēro SDK impulsa paziņojumu. Demonstrācijā SDK bibliotēka netiek ielādēta. Parastais demonstrācijas sirēnas indikators attēlo atsevišķo BioStar trauksmes simulāciju.

[BS2_ConnectDeviceViaIP](https://docs.supremainc.com/en/developer/biostar_sdk/bs2_connectdeviceviaip/) · [BS2_RunAction](https://docs.supremainc.com/en/developer/biostar_sdk/bs2_runaction/) · [BS2Action](https://docs.supremainc.com/en/developer/biostar_sdk/configuration_api/#bs2action)

### Ja Monitor rāda trauksmi, bet sirēna klusē

Spailes izvēle viena pati neieslēdz sirēnu. Aktivizē SDK režīmu vai konfigurē darbību BioStar durvju iestatījumos. Komanda **Atiestatīt trauksmi…** var apklusināt jau aktivizētu durvju trauksmi.

Atver **Apsardze…**, iezīmē durvis un spied **Sirēnas diagnostika…**. Logs paliek piesaistīts šo durvju ID arī pēc citas rindas izvēles. Tajā redzams katra veida pēdējais Monitor novērotais brīdinājums, arī pēc aizvēršanas vai atiestatīšanas. Pārbaudi laiku, lai nesajauktu to ar agrāku gadījumu.

| Avots | Ko pārbaudīt |
| --- | --- |
| Monitor taimeris | Pagājusi Monitor aizture. Salīdzini to ar **Held Open Time** BioStar. |
| BioStar notikums · 21504 vai 21760 | BioStar ziņo par piespiedu vai ilgstošu atvēršanu. Pārbaudi attiecīgo **Forced Open** vai **Held Open** darbību. |
| BioStar trauksme · 22016 vai 22528 | BioStar reģistrējis attiecīgo trauksmi. Pārbaudi darbības ierīces ID, spaili, aizturi un signālu. Šis ieraksts neapstiprina releja fizisku pārslēgšanos. |

Brīdinājumi atjaunojas kopā ar apsardzes datiem. Atverot diagnostiku vai nospiežot **Atjaunot**, Monitor fonā nolasa vienu `GET /api/doors/{id}` atbildi. Tas salīdzina aizturi ar `open_timeout`, parāda sensoru un slēdzeni un salīdzina Monitor atzīmi ar atpazītajām `trigger_actions` izejām. Iestatījumi netiek mainīti. Ja BioStar neatgriež šos laukus vai modeli nevar atpazīt, pārbaudi piesaisti BioStar. Sarakstā nav iekļautas atsevišķas kontrolieru un zonu darbības. Sakritība ar kādu durvju darbību vēl neapstiprina, ka tieši šī darbība vada sirēnu.

### Sirēnas atzīmes izvēle

1. Atver **Apsardze… → Izvēlēties durvis…** un iezīmē durvju rindu.
2. Sadaļā **Sirēnas atzīme Monitor** izvēlies ierīci pēc modeļa, nosaukuma un ID. Monitor vispirms parāda durvīm piesaistīto moduli, ja to var noteikt pēc API datiem.
3. Izvēlies izeju vai releju un spied **Lietot**. Piemēram, `OUT1 · #11002` un `OUT1 · #11003` ir divu dažādu moduļu spailes. Ieejas izmanto sensoriem un pogām. Tās redzamas lietojuma tabulā, bet sirēnai tās izvēlēties nevar.
4. Lai atbrīvotu Monitor piesaisti citām durvīm, izvēlies iepriekšējās durvis un spied **Noņemt**. Meklēšana vai uzraudzības atzīmes noņemšana pati par sevi piesaisti neatbrīvo.

| Modelis | Ieejas | Izejas | Releji |
| --- | --- | --- | --- |
| DM‑20 | 8 | `OUT0`–`OUT5` | `RLY0`–`RLY3` |
| CS‑40 | 8 un 2 AUX | `OUT0`–`OUT7` | `RLY0`–`RLY3` |
| CS‑20, DI‑24 | 6 un 3 AUX | `OUT0`–`OUT5` | 4, no tiem `RLY1` un `RLY3` paredzēti slēdzenēm |
| OM‑120 | 2 AUX | — | 12 |
| IM‑120 | 12 un 2 AUX | — | 2 |
| Secure I/O 2 | 2 | — | 1 |

Rosslare AY‑12K ir Wiegand lasītājs. Sirēnas pieslēgumam izvēlies kontrolieri vai moduli. Ja Monitor neatpazīst modeli, pieslēgvietas šai ierīcei nevar izvēlēties.

Monitor bloķē citu durvju sirēnām izvēlētās spailes šajā sesijā un atpazītās BioStar piesaistes, piemēram, slēdzenes releju, ierīces darbību vai Wiegand skaņas un LED izeju. Aizņemtās spailes izvēlnē ir pelēkas ar norādītu iemeslu. Monitor nolasa datus, atverot iestatījumus, un pārbauda tos atkārtoti pirms jaunas piesaistes apstiprināšanas. Ja BioStar atbild ar “Device is not connected to biostar”, Monitor turpina citu ierīču pārbaudi. Ja izvēlētās spailes aizņemtība pārbaudīta tikai daļēji, pārbaudi to BioStar un atzīmē **Piesaisti pārbaudīju BioStar**. Zināmās aizņemtās spailes paliek bloķētas. Ar **Pārbaudīt vēlreiz** var atkārtot datu ielādi. Ja neizdodas ielādēt pamatsarakstus vai trūkst piekļuves tiesību, jaunu piesaisti nevar saglabāt.

**Pārbaudes robežas.** Monitor redz tikai kontam pieejamos API laukus. Pārbaudi BioStar arī zonu darbības, citus lietojumus un fizisko vadojumu. Monitor piesaiste ir spēkā līdz atvienošanai un parādās apsardzes tabulā un trauksmes paziņojumos. Tā nerezervē spaili serverī un nemaina kontroliera darbības. Īstā pieslēgumā izeju izvēlies pats. Demonstrācijā katram no trim moduļiem jau izvēlēta sava `OUT1`. Izvēloties **Darbnīcu** un tad CS‑40, var redzēt citas sirēnas, darbības un slēdzenes aizņemtās spailes.

[Suprema ierīču specifikācijas](https://github.com/supremainc/docs/tree/b912d13003b4547c45a8293c1290f691ad51d34c/static/specs) · [DM‑20 spailes](https://github.com/supremainc/docs/blob/b912d13003b4547c45a8293c1290f691ad51d34c/static/img/en/device/name-function-each-part-dm20.svg) · [CS‑40 spailes](https://github.com/supremainc/docs/blob/b912d13003b4547c45a8293c1290f691ad51d34c/static/img/device/product-part-cs40.svg) · [Suprema SDK releju indeksu tabula](https://github.com/supremainc/docs/blob/b912d13003b4547c45a8293c1290f691ad51d34c/i18n/en/docusaurus-plugin-content-docs-developer/current/biostar_sdk/configuration_api.mdx#L1995-L2040)

### Fiziskā sirēna BioStar 2.9.10

1. BioStar sadaļā **Door** izvēlies konkrētās durvis. Pārliecinies, ka BioStar žurnālā redzama to atvēršana un aizvēršana. **Door Relay** vada slēdzeni. Atstāj to nemainītu.
2. Sadaļā **Alarm** pie **Held Open** spied **+ Add** un iestati **Held Open Time** ilgstošai atvēršanai. Piespiedu atvēršanai darbību pievieno atsevišķi pie **Forced Open**. Ja darbība jau ir, pārbaudi to pirms citas pievienošanas.
3. Pārbaudi DM‑20 vai CS‑40 ID, sirēnai paredzēto brīvo spaili un signālu. Piemēram, `RLY1` atbilst **Relay 1**, bet `OUT1` atbilst **Output 1**. Abas spailes var būt vienā BioStar sarakstā. Izvēlies pēc fiziskā apzīmējuma. Nelieto slēdzenes vai citas ierīces aizņemtu spaili.
4. Ja darbībai pieejams **Add Stop Option → Door Closed**, izvēlies to, lai sirēna apklustu pēc aizvēršanas. Apstiprini ar **Apply** gan darbību, gan durvju iestatījumus. Pārbaudi kontroliera savienojumu un sinhronizāciju. Uz testa durvīm pārbaudi katru trauksmes veidu, aizvēršanu un manuālo atiestatīšanu.

Ieslēdzot automātisko atiestatīšanu, Monitor pēc aizvēršanas pieprasa dzēst durvju trauksmi ar Local API. Kontroliera konfigurācija nosaka, vai šī komanda apklusina BioStar aktivizēto sirēnu. Konkrētā 2.9.10 servera portu izvēlni, sensora statusa formātu un sirēnas darbību pārbauda ar pieslēgtām iekārtām.

[Suprema notikumu kodu dokumentācija](https://docs.supremainc.com/en/developer/biostar_sdk/log_management_api/)

[Suprema BioStar 2.9.10 durvju trauksmju piemērs](https://github.com/supremainc/biostar2-docs/blob/main/i18n/en/docusaurus-plugin-content-docs/current/update/2910/how-to-use-cs20.mdx#L421-L432) · [DM‑20 un CS‑40 izeju kartējums un apturēšanas nosacījumi](https://docs.supremainc.com/en/developer/biostar_sdk/configuration_api/#bs2action) · [BS2_RunAction](https://docs.supremainc.com/en/developer/biostar_sdk/bs2_runaction/)

## BioStar API un pārbaudes

[Suprema notikumu tabulā](https://github.com/supremainc/docs/blob/b912d13003b4547c45a8293c1290f691ad51d34c/i18n/en/docusaurus-plugin-content-docs-developer/current/biostar_sdk/log_management_api.mdx#L321-L399) nodalīta slēdzene, sensors, trauksmes un autentifikācija. Žurnāls saglabā sākotnējo kodu. Biežākajiem kodiem ir latviski nosaukumi. Citiem kodiem izmanto servera nosaukumu vai **Cits notikums**.

| Pieprasījums | Izmantošana |
| --- | --- |
| `GET /api/devices`, `GET /api/doors` | Ierīču un durvju saraksti ar `limit` un `offset` |
| `GET /api/devices/{id}`, `GET /api/doors/{id}` | Papildu konfigurācijas dati pieslēgvietu pārbaudei, ja to trūkst sarakstos |
| `POST /api/events/search` | 24 stundu žurnāls un atsevišķs vēstures pieprasījums. Laikus nosūta UTC un kārto no jaunākā |
| `GET /api/event_types?setting_all=true` | Vienreiz pieslēdzoties ielādē papildu nosaukumus. Ja katalogs nav pieejams, pamata žurnāls turpina darboties |
| `POST /api/doors/{id}/clear_alarm` | Esošā manuālās un automātiskās atiestatīšanas komanda. Ja API neapstiprina komandu, Monitor rāda kļūdu |
| `POST /api/doors/clear_alarm` | Rezerves formāts tikai pēc konkrēta HTTP 400 atteikuma. Viena `DoorCollection.rows` rinda ar skaitlisku ID |

Suprema [BioStar 2 izlaiduma piezīmes](https://github.com/supremainc/biostar2-docs/blob/main/i18n/en/docusaurus-plugin-content-docs/current/revision/2714.mdx#L24) apraksta notikumu kārtošanu. [Ierīču lapošanas](https://github.com/nizami21/laravel-biostar2/blob/94850836a1dd7d561abac06bf3425267df6bb3ad/src/Resources/DeviceResource.php#L20-L26) un [notikumu kataloga](https://github.com/JonasDeBoeck/Access-Control-System/blob/50a0999c88dcda1da5946f3f24098d3cb69a3c3d/src/variables.js#L700-L735) pieprasījumi salīdzināti ar publiskiem integrāciju piemēriem. Pieslēgvietu pārbaude izmanto publiskos [ierīču darbību un Wiegand](https://github.com/cacayue/biostar1_tadapter/blob/55a1e3749ccd131ac7a5eb356c0792e404b68f1e/DeviceCollectionResponse.cs#L417-L510) un [durvju releju](https://github.com/SeifMortada/Suprema-App/blob/d813659c30247d508cedc9441017105f7fab6a10/app/src/main/java/com/seifmortada/applications/suprema/data/remote/response/DoorsDataClasses.kt#L79-L89) datu piemērus. Precīzos laukus un atļaujas pārbauda konkrētās BioStar 2.9.10 instalācijas Swagger dokumentācijā. Servera piekļuves datus ievada tikai savas instalācijas pieslēgšanās formā.

Bezsaistes testi izmanto demonstrāciju un simulētas API atbildes. Pēc atkarību uzstādīšanas palaid tos projekta mapē.

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests
```

## Faili

| Fails | Uzdevums |
| --- | --- |
| `main.py` | Programmas palaišana |
| `biostar/api.py` | HTTPS, autentifikācija un BioStar Local API |
| `biostar/window.py` | Pieslēgšanās forma, paneļi un tabulas |
| `biostar/jobs.py` | API izsaukumi fona pavedienā |
| `biostar/snapshot.py` | Datu ielāde un atsevišķu pieprasījumu kļūdas |
| `biostar/overview.py` | Notikumu nosaukumi, kodi un meklēšanas lauki |
| `biostar/guard.py` | Sensora stāvokļi, taimeri un aktīvās trauksmes |
| `biostar/guard_selection.py`, `biostar/siren_picker.py` | Durvju iestatījumi un sirēnas atzīmes izvēle |
| `biostar/siren_check.py` | Izvēlēto durvju trauksmes un BioStar pieslēgvietu diagnostika |
| `biostar/wiegand.py`, `biostar/module_tree.py` | Wiegand lasītāju atpazīšana un ierīču koks |
| `biostar/ports.py` | Modeļu pieslēgvietas un aizņemtības pārbaude |
| `biostar/guard_history.py` | Neatļautas atvēršanas vēsture |
| `biostar/theme.py`, `biostar/widgets.py`, `biostar/icons/` | Saskarnes vizuālais stils, ikonas un kopīgie elementi |
| `biostar/demo.py` | Bezsaistes parauga dati |

[Suprema BioStar 2 API dokumentācija](https://bs2api.biostar2.com/)
