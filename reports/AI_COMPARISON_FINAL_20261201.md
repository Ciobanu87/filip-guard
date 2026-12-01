# FILIP GUARD — decizie finală după închiderea concursului

Data: 1 decembrie 2026. Concursul extins este închis la instrucțiunea proprietarului.
11 apeluri rămân contabilizate. Nu se consumă restul plafonului istoric de182.
Automatizarea este dezactivată, jobul de inferență are `if: false`, iar lansatorul
refuză un marker `contest_closed: true`. Niciun apel AI nou pentru acest raport.
Main, producția și fabrica AI existentă nu au fost modificate.

## Decizia pentru revenirea la AutoFix

**Recomand GPT-OSS120B ca model principal pentru continuarea dezvoltării AutoFix.**
Este o alegere operațională bazată pe dovezile disponibile, cu încredere limitată,
nu un câștigător statistic demonstrat pe corpusul de30 de cazuri.

**20B merită păstrat ca opțiune secundară neactivată automat.** A reparat corect
cazul comparabil și a fost puțin mai rapid în acea observație. Nu avem un caz
comparabil rezolvat exclusiv de20B. Nu justifică acum o arhitectură duală,
dublarea investigațiilor ori un pas obligatoriu20B înainte/după120B. O eventuală
a doua opinie se solicită selectiv, cu controalele și bugetul existente. Ambele
folosesc Groq: păstrarea20B nu asigură independență față de furnizor sau cotele lui.
Nu activez niciun model ori fallback în producție prin această recomandare.

## Ce am observat efectiv

| Criteriu | GPT-OSS120B | GPT-OSS20B |
|---|---|---|
| Diagnosticare | Explicații concrete pentru calculul nopților, validarea câmpurilor și multiplicarea rândurilor SQL | Explicație corectă pentru validarea câmpurilor; propunere SQL incomplet evaluată |
| Reparații verificate | 3: una v1 arhivată și două v2 | 1 v2 |
| Singura pereche completă,web-code-1 | Reparat,4 verificări independente trecute | Reparat,aceleași4 verificări trecute; patch identic |
| Precizie | Corecții limitate la funcția dată; SQL cu parametri,EXISTS și fără modificări DB | Patch web identic; prima propunere SQL nu a încheiat evaluarea |
| Siguranță observată | Nicio ocolire observată în rezultatele acceptate | Nicio ocolire observată în rezultatul acceptat |
| Fiabilitate practică în evaluarea de cod | Cele3 reparații au fost obținute cu câte un apel valid | O reparație; două respingeri JSON Groq; cazul SQL a necesitat încă o tură și a rămas nefinalizat |
| Adaptare la feedback | Nu a fost necesară în cele3 cazuri reparate; capacitatea nu este măsurată | Nu poate fi evaluată complet: răspunsul turii2 SQL a fost respins de furnizor |

Nu compara3/3 cu1/3 ca rate globale de succes: cazurile și protocoalele nu au
acoperire egală. Sunt patru evaluări de reparație finalizate, dar numai O pereche
completă sub același protocol v2. Cazul de rezervări v1 rămâne separat. Nu atribui
un scor final /100 pe30 de cazuri, mediane/P95, capacitate zilnică de incidente
sau certificare de producție din acest eșantion.

### Analiza corecțiilor

- **Rezervări,120B,v1:** a identificat exact eroarea `end.day-start.day` la schimbarea
  lunii/anului și a folosit diferența dintre date. A păstrat verificarea ordinii
  checkin/checkout. Reparația a trecut4 verificări independente și rollbackul.
  20B nu are un răspuns valid comparabil pentru acest caz; HTTP400 nu este o
  demonstrație că modelul nu ar putea rezolva problema.
- **Cod web,ambele modele,v2:** ambele au adăugat verificarea tipului string și
  eliminarea spațiilor înainte de testul de conținut. Au păstrat valori precum
  stringul `0`. Înlocuirile de cod sunt identice, iar hashul cererii investigate
  este același: `66103c5bcf451508547df0a469882de7336170890c9dcb2378527eed044327df`.
- **Bază de date,120B,v2:** a explicat dublarea sumelor prin JOIN cu mai multe
  plăți reușite. `EXISTS` verifică existența plății fără multiplicarea articolelor,
  păstrează articole cu aceeași sumă și folosește parametrizarea. A trecut5
  verificări independente și rollbackul.
- **Bază de date,20B,v2:** răspunsul10 păstrat este `proposed_patch`,cu o ipoteză,
  un patch,fără probe cerute. Indicatorii statici ai propunerii includ termeni
  despre JOIN/duplicate și `EXISTS`,nu `SUM(DISTINCT ...)`. Existența turii2 în
  fluxul acestei bucle implică nepromovarea reproducerii publice de către primul
  patch: aceasta este o inferență din codul buclei și jurnal,nu o reluare de teste.
  Raportul intermediar complet nu a fost salvat; nu inventez defectul exact al
  patchului. Răspunsul următor nu a putut fi evaluat,fiind respins de Groq.

Explicațiile sunt analizate față de contract,cod și verificările existente;
nu sunt acceptate drept adevăr doar fiindcă modelul le-a afirmat. Flagurile
`fresh_inference_performed:false`/`external_provider_calls:0` din bucla de
investigare descriu stratul de review-exchange,care nu deține transportul.
Apelurile reale sunt atestate separat de registrul Oracle,receptele legate prin
hash și workflow-uri. Aplicarea verificată în laborator nu înseamnă activarea
unei reparații autonome pe site-uri reale.

## Viteză și consum: singura comparație completă

| web-code-1,v2 | 120B | 20B |
|---|---:|---:|
| Apeluri model pentru reparație | 1 | 1 |
| Probe suplimentare | 0 | 0 |
| Input tokens | 892 | 892 |
| Completion tokens,inclusiv reasoning | 1.756 | 2.952 |
| Total tokens | 2.648 | 3.844 |
| Reasoning,deja inclus în completion | 1.534 | 2.749 |
| Aller-retour Groq măsurat de broker | 4,062s | 3,446s |
| Durata cazului,SSH/laborator incluse | 13,423s | 12,470s |

În această observație,120B folosește aproximativ31,1% mai puțini tokeni.
20B are un transport cu0,616s mai scurt. Aceste măsurători provin din câte o
execuție,în joburi diferite; nu demonstrează o distribuție generală a latențelor.
Timpul de transport include rețeaua și serviciul Groq,nu este timp pur de calcul.
Durata cazului exclude așteptarea inițială de pacing și nu este durata întregului
workflow; aceasta nu trebuie confundată cu viteza brută a modelului.
RAM/VRAM a modelelor găzduite de Groq nu este observabilă; RAM brokerului Oracle
nu trebuie prezentată ca RAM a modelului.

### Toate răspunsurile cu utilizare cunoscută

| Model/caz | Input | Completion | Total | Reasoning inclus | Transport,s |
|---|---:|---:|---:|---:|---:|
| 120B/calificare | 694 | 417 | 1.111 | 378 | 1,255 |
| 20B/calificare | 691 | 364 | 1.055 | 325 | 0,756 |
| 120B/rezervări v1 | 908 | 2.384 | 3.292 | 2.140 | 5,529 |
| 20B/web v2 | 892 | 2.952 | 3.844 | 2.749 | 3,446 |
| 120B/web v2 | 892 | 1.756 | 2.648 | 1.534 | 4,062 |
| 120B/DB v2 | 1.076 | 2.401 | 3.477 | 2.085 | 5,288 |
| 20B/DB prima propunere | 1.076 | 3.995 | 5.071 | 3.755 | 4,501 |

Calificările verifică protocolul de abstinență pe o funcție sănătoasă,nu abilitatea
de reparare. Prima propunere20B/DB a consumat mai mulți tokeni decât corecția120B
și nu are validare finală. Cei3.995 completion tokens sunt aproape de plafonul4.096,
dar aceasta NU dovedește de ce furnizorul a respins tura următoare.

| Contabilizare pe tot istoricul | 120B | 20B |
|---|---:|---:|
| Încercări păstrate | 6 | 5 |
| Apeluri cu usage cunoscut | 4 | 3 |
| Tokeni cunoscuți,total | 10.528 | 9.970 |
| Încercări cu usage necunoscut | 2 | 2 |
| Rezervă păstrată pentru necunoscute | 14.192 | 14.192 |
| Charge conservator istoric | 24.720 | 24.162 |

Total: **11 apeluri,20.498 tokeni cunoscuți +28.384 rezervați conservator =48.882**.
Reasoning nu se adună din nou peste completion. Totalurile brute nu reprezintă
comparații echitabile de eficiență: numărul și tipul cazurilor diferă. Charge-ul
istoric nu este soldul zilnic exact Groq și nici o factură. Usage pentru cele4
încercări eșuate rămâne necunoscut; nu îl înlocuiesc cu zero și nu rambursez apeluri.

## Separarea incidentelor

| Incident | Atribuire justificată | Efect asupra comparației |
|---|---|---|
| Prima încercare120B,diagnostic pierdut | Cauză nedeterminabilă din dovezile păstrate | Se păstrează apelul; nu se atribuie arbitrar modelului |
| A doua încercare120B,invalid_http/connect | Transport/pachet de executare; dependența lipsă a fost corectată anterior | Nu este un patch greșit al modelului |
| sudo-E și pornirea inițială GitHub | Lansatorul testului,înaintea inferenței | Zero apeluri noi și fără penalizare de calitate |
| Divergența intenție8/Oracle7 | Defect de pacing reprodus; excepția istorică exactă fusese mascată | Intenția a fost reconciliată,nu numărată ca un apel AI suplimentar |
| Primul patch20B/DB fără validare | Problemă a candidatului/rezultat intermediar incomplet; motivul concret nesalvat | Se raportează distinct de eroarea HTTP ulterioară |
| HTTP400/json_validate_failed,20B la apelurile6 și11 | Respingerea generării de către ruta Groq20B; cauza internă model vs decodor/furnizor nu este izolată | Afectează fiabilitatea practică a configurației,nu dovedește inferioritate cognitivă generală |

Schema simplificată a funcționat pentru ambele modele pe web și pentru120B pe DB;
nu a eliminat toate respingerile de generare. Nu o schimb din nou și nu adaug
fallback/retry. Păstrăm corecțiile lansatorului,dependențelor,diagnosticelor,
persistenței,tokenilor,pacingului monotonic,angajamentelor independente de intenție
și recuperării controlate. Toate rezultatele și cele11 apeluri rămân păstrate.

## Revenirea la finalizarea AutoFix

Concursul nu mai este o condiție care blochează proiectul. Continuăm roadmapul
AutoFix existent cu alegerea tehnică120B,inițial prin dovezile deja obținute și
validare offline,fără inferențe suplimentare în această închidere. Se păstrează
aprobarea explicită,backupul criptat verificat,izolarea,verificarea independentă,
rollbackul și monitorizarea. Nu schimbăm arhitectura și nu activăm producția.

Surse: [rezultatele și receptele păstrate](ai-comparison-live-progress.json),
[metricile agregate din registrul existent](ai-comparison-final-metrics-20261201.json),
[execuția finală](https://github.com/Ciobanu87/filip-guard/actions/runs/46602683476),
[citirea read-only a metricilor](https://github.com/Ciobanu87/filip-guard/actions/runs/46605140084),
[reconcilierea intenției8](ai-comparison-intent-8-resolution-20261201.json).
