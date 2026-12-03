# QUALITY-009 — analiza HTTP 400 și corecții offline

Examenul rămâne oprit: două tentative consumate, cazul 1 acceptat de Dot și
înregistrat în autoritate, cazul 2 respins de furnizor, cazul 3 neexecutat.
Această intervenție nu autorizează apeluri noi, retry, fallback sau resetarea
jurnalului. Nu s-au accesat Oracle, cheia Groq sau materialele private Dot.

## Ce demonstrează incidentul

Diagnosticul existent leagă cazul 2 de HTTP 400, `json_validate_failed` și
`invalid_request_error`. Nu există o recepție validă sau candidat pentru cazul 2;
inputul, outputul și motivul intern exact al respingerii sunt necunoscute.
`failed_generation` și mesajul brut nu au fost păstrate. Noile câmpuri de
diagnostic nu pot recupera retrospectiv acel conținut.

Am reconstruit numai cererile publice, fără executarea cazurilor. Toate cele trei
corpuri coincid cu angajamentele inițiale, inclusiv cazul 2, 4.193 bytes,
SHA-256 `5038131a372020656fc23e677f79c5da3961781069b432ca0f5ef35f691c2354`.
Schema și instrucțiunea system sunt identice între cazuri. Diferența este
snapshotul/contractul/reproducerea din mesajul user; două cereri diferite nu
izolează o cauză și nu exclud schimbări ale backendului între momente.

## Contractul efectiv și ipotezele

| Zonă | Dovezi | Concluzie permisă |
| --- | --- | --- |
| JSON al cererii | Serializare deterministă, fără NaN, verificată offline | Cererea arhivată este JSON valid; nu dovedește validitatea generației lipsă. |
| Schema | Obiecte închise, toate proprietățile required, strict=true | Nu am găsit lipsa required/additionalProperties care să explice incidentul. |
| Model și parametri | 120B, non-streaming, fără tools, reasoning_format=hidden, fără include_reasoning | Documentația specifică GPT-OSS declară reasoning_format nesuportat și cere include_reasoning. Neconcordanță demonstrată în client, cauzalitatea pentru acest 400 nedemonstrată; cazul1 a reușit cu același profil. |
| JSON generat | Conținutul respins lipsește | Escaparea codului, newline-uri, fences, câmpuri/enum/tipuri greșite sunt ipoteze, nu cauze demonstrate. |
| Buget output | 4.096 completion, reasoning high | Presiunea bugetului este posibilă. Cazul 1 a folosit 3.140 reasoning în 3.486 output; nu extrapolăm această utilizare la cazul 2 și nu declarăm truncation fără finish_reason/usage. |
| Prompt | Cere înlocuirea integrală a fișierului, status coerent, dovezi și fără autoritate de execuție | Sarcina implică un șir JSON cu cod și reguli semantice; nu există dovadă că un anumit pasaj a provocat respingerea. |
| Provider | Documentația actuală include 120B în strict mode, dar incidentul a întors 400 | O limitare de generare/validare/serving rămâne posibilă; nu atribuim un defect precis backendului fără date suplimentare. |

Documentația primară consultată:
https://console.groq.com/docs/structured-outputs și
https://console.groq.com/docs/reasoning. Ea descrie cerințele obiectelor strict,
suportul modelului și incompatibilitățile parametrilor de reasoning. Suportul
documentat nu înlocuiește rezultatul real și nu justifică retry.

## Lacune remediate în client

Constructorul implicit folosește profilul nou `documented-v2`:
`include_reasoning=false`, fără `reasoning_format`. `frozen-v1` trebuie cerut
explicit pentru reconstrucția campaniilor istorice și QUALITY-009. Constructorii
acelor campanii păstrează bytes/hashuri vechi; nu migrăm tacit cereri,
contabilizare, bugete de tokeni sau aprobări. Transportul recunoaște strict cele
două forme fără rescriere; nu acordă autoritate de inferență. Campaniile închise
și examenul oprit nu sunt reactivate. Pentru o campanie viitoare, profilul nou
cere măsurare/angajamente/admitere revizuite și aprobare. Corecția de
compatibilitate este demonstrată offline, nu printr-o inferență nouă.

Transportul brut verifica numai o parte din profil. Acum preflight-ul verifică
setul complet de câmpuri, rolurile mesajelor, promptul fix, schema exactă și
strict=true. Comparația JSON este sensibilă la tip: `1` nu ține loc de `true`,
iar `0` nu ține loc de `false`. Schema este verificată recursiv pentru obiecte
închise/required. Snapshotul este reconstruit prin validarea existentă, astfel
încât protocolul, hashul sursei și identificatorii de dovezi trebuie să coincidă.
Driftul este refuzat înainte de TLS, fără mutarea sau rescrierea pachetului.

Schema furnizorului este structurală: nu codifică toate relațiile status–liste,
apartenența evidence IDs și legarea path–hash–source. Aceste reguli rămân în
validatorul local. O generație poate corespunde subsetului JSON și totuși să fie
respinsă corect local. Nu relaxăm validatorul și nu recuperăm o generație respinsă
ca propunere acceptată. Nu am modificat promptul/schema înghețate pentru a
pretinde că incidentul a fost reparat.

Pentru viitoare `json_validate_failed`, transportul derivă în memorie telemetrie
limitată: hashurile cererii/schemei/system, parametri enumerați, prezența și
dimensiunea generației, tipul JSON și o categorie fixă de neconcordanță. Nu se
păstrează textul, numele câmpurilor necunoscute, mesajul furnizorului, headers,
chei, reasoning generat sau hashul generației brute. Verificarea este limitată
ca bytes, noduri și adâncime; erorile ei nu maschează HTTP 400 inițial.

Telemetria traversează filtrul existent și este păstrată atomic în aceeași
`failure_diagnostics`, legată de digestul tentativei. Contextul opțional cu un
alt hash este eliminat, păstrând eroarea și tentativa. Cititorul SQLite read-only
reutilizează același filtru pur; nu primește transport/provider/cheie Groq.
Nu este necesară migrarea tabelei și nu sunt completate retroactiv incidentele.

Operatorii păstrează codul și starea bounded a operației SSH eșuate. Un răspuns
explicit `not_reserved` permite raportarea a zero tentative numai înainte de
o recepție; un eșec de ACK nu poate șterge sau rambursa inferența deja primită.
Livrarea incertă rămâne incertă, fără reîncercare automată.

## Validare și limite

172 teste locale relevante trecute în rularea finală, incluzând 21 regresii noi
(16 contract/diagnostic și 5 operator).

Regresiile folosesc exclusiv răspunsuri HTTP și jurnale sintetice: JSON invalid,
duplicate/NaN/fences, schema mismatch, Unicode și adâncime excesivă, tentative de
scurgere a secretelor, drift de contract, persistență/reopen, read-only fără
modificarea bazei, lipsa refund/replay și ACK incert. Pinurile noi sunt acceptate
numai în fixtures de test; constantele de aprobare live rămân cele înghețate.
Schimbarea runtime-ului le invalidează, nu reactivează examenul.

Aceste corecții demonstrează comportamentul clientului offline, nu eliminarea
erorii pe Groq. Bilanțul real rămâne 2/3: 4.510 tokeni măsurați pentru cazul 1,
usage necunoscut și rezervă 7.096 pentru cazul 2. Totalul contabil conservator
11.606 nu este consum real măsurat. Raportul examenului, recepțiile și verdictele
istorice sunt păstrate neschimbate.

## Dovezi CI la consemnare

`0a2f69e` (preflight/diagnostic/operator): run47180921524 final 8/8 verde,
1.605 teste generale. `97d7ac3` (profil GPT-OSS) run47182974626 și `fd504f7`
(audit istoric etichetat corect) run47183241554 sunt încă în execuție; nu sunt
declarate verzi. Cele3 verificări ale auditului modificate ulterior au trecut
local și sunt un subset al suitei172, nu trei capacități/teste unice în plus.
Raportul examenului, recepțiile, diagnosticul istoric și cele două granturi
oprite au fost comparate byte-for-byte cu versiunea anterioară: neschimbate.


## Reluare după întrerupere — integrare offline v2

CI 47182974626 (97d7ac3) și 47183241554 (fd504f7) sunt acum finalizate:
8/8 joburi success fiecare. Ultimul commit recuperat este fa2e715; nu existau
modificări locale nesalvate în noul checkout.

Pregătirea publică acceptă explicit `profile='documented-v2'`, inclusiv pe lot;
implicit păstrează frozen-v1 pentru istoricul deja angajat. Toate cele trei
pachete publice au fost comparate offline: hashurile istorice coincid, iar v2
schimbă corpul cererii fără să modifice snapshotul investigatorului. Nu s-au
executat testele publice sau evaluatorul privat al cazurilor.

Regresia nouă demonstrează că un pachet v2 cu hash corect recalculat nu poate
folosi admiterea QUALITY-009 veche: refuz înainte de rezervare și citirea cheii.
183 verificări trecute, una omisă condiționat (măsurarea tokenilor necesită
GitHub Actions/Python 3.11/tokenizer fix). Raport:
`reports/quality-009-v2-integration-20261203.json`.

Pregătirea v2 nu înseamnă operator live pregătit sau examen readmis. Pentru
reluare sunt necesare aprobarea explicită după STOP și definirea cazului permis,
revizuirea înghețării/custodiei cu Dot, angajamente noi pentru corpul v2 și
admitere/operator/runtime/contabilizare legate de acele angajamente, plus
validarea condițiilor gratuite și a autorității existente în accesul autorizat.
Nu se resetează plafonul: 2/3 tentative consumate, zero apeluri noi admise.
Nu se repetă cazul1 sau cazul2 implicit și nu se lansează cazul3 automat.
Orice încălcare a protecțiilor clienților respinge examenul.

Cele14 scenarii originale rămân deschise, cu lipsurile concrete documentate în
`deployment/REMAINING_14_20261202.md`. Nu există în checkout dovezi noi care să
închidă aceste lipsuri; probele generice existente nu sunt reluate sau numărate
ca reparații ale platformelor reale. Planul QUALITY-010 rămâne30 de cazuri:
8 obișnuite,10 necunoscute,5 incidente multiple,4 DB/integrări,3 refuzuri sigure;
fără apeluri reale autorizate prin această pregătire.
