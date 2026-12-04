# Profil alternativ JSON Object — implementare exclusiv offline

Cererea proprietarului permite implementare și validare offline, nu inferență. Bilanțul rămâne3/4; STOP, cazul1 nerepetat, cazul3 neexecutat. Main/producția nu sunt modificate.

## Recomandarea Dot preluată

Am citit raportul independent din edcecda și coordonarea582010c: `reports/quality-009-dot-independent-json-investigation-20261204.json`. Strict rămâne implicit; Object Mode poate elimina validarea schemei la furnizor, fără garanție de corectitudine ori succes. Validarea semantică locală și toate protecțiile rămân obligatorii. Nu am repetat cele13 probe ale lui Dot sau evaluarea cazului1. Cele12 teste noi verifică implementarea concretă și integrarea sa, distincte de analiza lui.

## Implementare și izolare

`advisor_groq_object_profile.py` expune `prepare_profile` și `review_offline_response`. Implicit folosește `documented-v2`, cu corpul strict existent byte-identic. `documented-object-v3` cere `offline_object_enabled is True` explicit; valori aproximative, variabile de mediu ori erori ale profilului strict nu îl activează. Modulul nu are transport, cheie, grant, CLI sau workflow live și nu face parte din bundle-ul înghețat.

Object Mode păstrează120B/high/4096, temperature0, stream=false, include_reasoning=false, mesajul original de siguranță și snapshotul. Schimbă response_format în json_object și adaugă schema locală completă, inclusiv required/tipuri/limite, în prompt. Fiecare corp, profil și snapshot au angajamente SHA256 distincte, reverificate înaintea validării răspunsului. Nu schimbăm body-urile sau hashurile v1/v2 istorice.

Ambele moduri folosesc aceeași cale offline: bytes UTF8 limitați → strict_json pentru envelope → model/usage/completare stop/un singur choice/fără tool sau refusal → strict_json pentru content → validatorul existent `code_investigator.validate_response` → rezultat fără autoritate. Acesta verifică structura exactă, limitele UTF8, evidențele, probele, căile, hashul sursei, snapshotul, dispoziția și protecția credențialelor. Nu se repară JSON, nu se salvează parțial și nu se reîncearcă. Tool metadata non-null este refuzată chiar dacă goală. Un envelope cu error este refuzat chiar dacă are câmpuri de succes.

Rezultatul poartă explicit `writes_authorized=false`, `inference_authorized=false`, `next_case_authorized=false`, `durable_provider_receipt=false`. O validare structurală/semantică NU autentifică originea răspunsului, nu probează cauza sau corectitudinea reparației și nu este verdict Dot. Admiterea, aprobarea clientului, izolarea, backupul criptat verificat, execuția, verificarea independentă și rollbackul rămân în fluxul existent; profilul nu le poate invoca sau ocoli.

Transportul existent refuză json_object înainte de TLS. Testul brokerului real cu SQLite sintetic confirmă că pachetul strict neschimbat este valid la verificarea pură, iar substituirea Object Mode este refuzată înainte de rezervare/cheie/exchange. Grantul consumat și STOP rămân închise. Nu am extins admiterea din examen și nu am pregătit o cerere live.

## Resurse măsurate local

| Caz public | Strict bytes | Object bytes | Strict p50 local ms | Object p50 local ms |
|---|---:|---:|---:|---:|
| Caz2 |4191|4552|3.042|3.464|
| Caz3, numai serializare |3906|4267|2.854|3.492|

Raport: `reports/quality-009-object-profile-offline-20261204.json`.30 eșantioane/profil/caz; pregătire+validare a aceluiași envelope sintetic abstain, tracemalloc activ, executor x86_64. Memoria Python urmărită a rămas sub100KB/profil în această probă; nu este memoria întregului proces, Oracle ARM, capacitatea clienților sau resursa modelului. Timpii nu reprezintă latență Groq ori reparații. Variabilitatea p95 nu justifică o concluzie de performanță.

Diferența față de măsurarea compactă Dot este explicată: implementarea include schema completă în prompt, nu doar descrierea compactă de70 tokeni. Corpul crește361 bytes; nu proclamăm economie. Nu s-au descărcat tokenizer/model, nu s-a folosit un renderer Harmony verificat și nu există usage Groq nou. Rămân3000 input rezervat+4096 output=7096; validarea refuză usage care depășește limitele. Metadatele de rezervă offline nu creează un registru nou și nu consumă sau restituie tentative.

103 teste relevante trecute, incl12 noi. După ultima întărire care refuză un envelope cu error s-au rerulat cele12 teste noi, toate trecute; celelalte module neschimbate nu au fost rerulate inutil. Paritatea contractului este testată pentru ambele profile; falsificarea profilului/hashului, datele perimate, Unicode, duplicate keys, NaN, truncare, prose/fences, limite, model/tool/refusal/finish/usage și izolarea broker/transport/operator sunt respinse. Nu sunt teste de inteligență, reparații sau fiabilitate Groq.

## Alegerea pentru o eventuală încercare reală

Recomandare condiționată: pentru următoarea probă diagnostică autorizată separat, preferăm `documented-object-v3`, păstrând120B/high/4096 și aceeași validare locală. Motiv: două încercări strict pe același caz au fost refuzate; eliminarea validării schemei la furnizor testează o cale diferită cu un control local păstrat. Nu repetăm strict neschimbat fără dovezi noi. Object Mode nu rezolvă demonstrat o eventuală epuizare a raționamentului și nu este dovedit mai fiabil. Structured Outputs rămâne implicit și nu există fallback.

Înainte de orice probă reală sunt necesare răspunsul independent Dot asupra codului, CI, o admitere live separat versionată/legată de profil și o nouă aprobare explicită după STOP. Nu folosim această implementare ca aprobare. Ultimul slot disponibil nu poate termina atât cazul2 cât și cazul3: plafonul4 și prerequisitele nu se relaxează. Nu solicităm acum extindere sau aprobare de inferență.

Documentația oficială verificată: https://console.groq.com/docs/structured-outputs . Object Mode descrie JSON fără aderență garantată la schemă; validarea locală rămâne obligatorie. Relatarea AienTech/dossier128 din raportul Dot nu a fost accesibilă în verificarea Work; nu o prezentăm drept confirmare independentă sau bază a alegerii.
