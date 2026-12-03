# Examenul 009 — brokerul existent, trei cazuri Dot

Aceasta este pregătire executabilă, nu autorizare de inferență sau dovadă de
inteligență. `operations_quality_exam.py` afișează numai planul. Nu face dispatch,
nu citește chei și nu deschide un registru local care să înlocuiască autoritatea.

## Predarea și modificările

Predarea publică Dot este fixată la SHA-256
`9fbd582fe1dbb520c81085a5dc0c546590b0a73ac0f4f5c60e11a1ab7a178811`.
Cele trei pachete sunt reconstruite prin `advisor_groq.comparison_body`; corpul,
dimensiunea și hashul investigației trebuie să coincidă exact cu angajamentele
Dot. Nu este suficient un ID ori un hash calculat dintr-un obiect arbitrar.

Scope-ul rezultat este
`0b249baeabc5227ea8a8765a310b1520007ddcdebe405c573e9d0610587dd4d0`.
Configurația publică este permisă numai la acest hash. Oracolul, referința,
controlul sănătos și verificările ascunse nu sunt citite ori incluse în bundle.
Manifestul vechi are în continuare hashul
`faebe528e7cb76f47299eea39492c40dbc5e30f6c19606017a7e8bd4bd6633ec`.

În cele 14 surse ale freeze-ului Dot, numai `budget.py` a primit extensia de
admitere. Celelalte 13 fișiere sunt identice. Investigatorul, promptul, schema,
laboratorul, backupul și corpurile AI nu au fost modificate după predarea Dot.
Bundle-ul executabil nou include explicit extensia, este legat de hash și se
încarcă prin lansatorul existent, în memorie, în procesul dedicat fără privilegii.
Nu se instalează servicii sau pachete pe Oracle.

Verificarea Work acoperă cronologia commiturilor, cele 13 surse neschimbate,
identitatea corpurilor și codul de separare. Nu este o atestare a permisiunilor
fișierelor private ale Dot și nu înlocuiește revizuirea independentă solicitată
ChatGPT. Testele ascunse rămân la evaluator; nu le solicităm pentru a „verifica”
independența prin expunerea lor investigatorului.

## Aceeași autoritate, fără reset

Folosim `ComparisonLedger`, `ComparisonBroker`, protocolul de recepție/ACK și
transportul SSH fix existente. `quality009_preparation` adaugă numai metadata
scope-ului în același SQLite. Păstrează cele 11 rânduri istorice, inclusiv cele
patru consumuri necunoscute, bindingul și plafonul global 182. Nu există un al
doilea registru, un plafon nou de 182 sau un contor inițializat la zero.

Înregistrarea pregătirii verifică exact 11 încercări terminale (7 complete, 4
failed), distribuția 6/5 pe modele și aceleași sume cunoscute/rezervate ca exportul
salvat. O intenție `reserved`/`received` nu este declarată reconciliată. Hashul
întregului istoric anterior este păstrat; orice schimbare ulterioară blochează
examenul, nu reface ancora automat. Metadata nu acordă dreptul de a apela AI.

Examenul admite numai 120B și un singur turn pentru fiecare dintre cele trei ID-uri
noi. Maximum trei încercări în total, inclusiv eșecuri; cel mult 14 rânduri după
examen. Nu reutilizăm ID-urile concursului. Retry-ul, modelul de rezervă și
următoarea inferență după eșec/abținere/rezultat incert sunt blocate.

## Contabilizare și oprire

Politica existentă rezervă 3.000 input + 4.096 completion, inclusiv reasoning:
7.096/apel, maximum 21.288 pentru cele trei cazuri. Contabilizarea efectivă
folosește usage-ul răspunsului; reasoning nu se adună din nou. Consumul necunoscut
păstrează rezerva, iar usage-ul observat peste limită păstrează valoarea mai mare
și oprește. Nu există refund pentru eroare, timeout sau răspuns pierdut.

Rămân limita rulantă comună 160.000, intervalul global minimum 61 s, timeoutul
apelului existent și refuzul regresiei ceasului. Tokenizarea offline a textelor
noilor corpuri folosește aceleași trei artefacte verificate anterior în mediul CI
CPython 3.11. Descărcarea artefactelor este HTTPS; codificarea este efectuată cu
rețeaua blocată. Nu este un renderer complet al promptului Groq și nu emite o
recepție de cotă disponibilă. Nu au fost repetate calificările modelelor sau
reparațiile Dot. Configurația CI nu s-a modificat.

O aprobare expirată, cotă insuficientă sau necunoscută fără politica explicită de mai jos, date boolean în
locul numerelor, scope vechi, lipsa revizuirii custodiei, lipsa gratuității ori
billing activ blochează înainte de rezervare și de citirea conținutului cheii.
Contorul este revalidat înaintea citirii cheii și după răspuns. Nici o excepție nu
comută la 20B sau nu trimite un al doilea apel.

## Secvența efectivă după aprobarea finală

1. Operatorul pregătește `components()` și verifică hashul bundle-ului aprobat.
   `prepare_operation(..., action='exam-enroll', expected_calls=11)` produce numai
   comanda și stdin; dispatch-ul folosește funcția existentă `dispatch_comparison`.
   Autorizația SSH distinctă cere și `FG_QUALITY_EXAM_AUTHORIZED=1`, repo/ref dev
   exacte și mecanismul de host-key pinning existent. Nu am activat aceste flaguri.
2. `exam-status` citește metadata și hashul real al celor 11 încercări, fără cheie
   sau inferență. Nu se inventează în avans acest hash și nu se schimbă istoricul.
   Metoda poate fi utilizată după înregistrarea keyless a pregătirii.
3. Operatorul produce dovada proaspătă pentru scopul exact, legată de hashul
   configurației și de ancora autorității, nu de un contor din CI. Dovada are
   maximum 300 s valabilitate și cere Free, billing dezactivat, permisiuni model,
   politica de cotă admisă de mai jos, consimțământ sintetic, custodie revizuită, rezervare
   aprobată și aprobarea distinctă a inferenței. Pentru primul apel sunt necesare
   minimum 3 requesturi, 7.096 tokeni/minut și 21.288/zi în dovada curentă
   pentru modul verificat; modul sold-necunoscut folosește exclusiv limitele
   configurate și consimțământul explicit descrise mai jos.
4. `prepare_operation(..., action='execute', case=..., approval=proof)` generează
   numai pachetul admis. Fără aprobare distinctă nici acest pas nu pregătește o
   execuție reală. Autoritatea verifică din nou toate porțile, rezervă în același
   SQLite, apoi citește cheia existentă și face un singur apel.
5. Răspunsul validat este persistat de autoritate înainte de stdout/SSH. Se
   recuperează cu `recover` dacă răspunsul s-a pierdut; nu se reinferă. `ack` este
   idempotent pentru aceeași recepție. O livrare incertă rămâne blocată.
6. Dot primește candidatul exact și recepția, fără schimbarea candidatului de către
   Work. Dot verifică oracolul, cauza, regresiile, aprobarea de laborator, backupul
   criptat/readback, aplicarea, verificarea independentă, rollbackul și tranzacția
   nouă. Nu confundăm verdictul unui test de broker cu verdictul de reparație.
7. `exam-verdict` cere un canal de evaluator revizuit, SHA-256 al candidatului,
   hashul oracolului și al evaluatorului deja angajate. Verdictul este imuabil.
   Lipsește/este negativ/stale: nicio inferență următoare. `accepted=True` din
   date neîncrezătoare sau din răspunsul AI nu este un canal de încredere.
8. Numai după verdictul pozitiv și dovada proaspătă pentru politica aprobată se poate trece la cazul
   următor. Dacă dovezile expiră între cazuri, se oprește. Aprobarea de maximum
   trei apeluri nu permite inventarea unui nou sold sau o a patra încercare.

Repetiția Work utilizează un registru și răspunsuri fictive, inclusiv candidați
intenționat nereparați și verdicte fictive marcate ca atare. Verifică mecanica
protocolului și protecțiile, nu oracolul Dot ori inteligența unui model.

## Ce nu declarăm demonstrat

Nicio inferență nouă sau acces Oracle nu a fost executat. Gratuitatea și cotele
actuale ale contului nu rezultă dintr-un export vechi. Atestarea privată a custodiei
nu rezultă numai din hashuri. Revizuirea independentă și dovada curentă a contului
sunt condiții de execuție, alături de aprobarea proprietarului; nu le bifăm prin
cod. Criteriul 009 și cele 14 cazuri de catalog nu sunt închise prin aceste teste.
Main, producția și migrarea Next.js rămân neatinse.

## Sold exact necunoscut — opțiune neactivată

Politica `owner-approved-unknown-balance-v1` necesită aprobarea finală explicită
pentru acest risc, distinctă de aprobările concursului precedent. Păstrează
`remaining_quotas_confirmed=false` și cele trei valori rămase `null`; nu produce
un sold fictiv. Planul Free fără facturare și limitele CONFIGURATE sunt condiții
separate. Praguri de admitere: cel puțin 1 RPM, 3 RPD, 7.096 TPM și 21.288 TPD;
limitele declarate de proprietar le depășesc. Aceste praguri nu demonstrează
capacitatea disponibilă în acest moment și nu garantează finalizarea examenului.

Permisiunea efectivă pentru 120B și custodia independentă rămân obligatorii.
GET-ul anterior nu demonstrează permisiunea de inferență. Nu se fac GET-uri,
autentificări sau apeluri de probă suplimentare pentru lansare. Dovada de
aprobare expiră în 300 s și trebuie să fie valabilă la fiecare admitere.

Se execută secvențial maximum trei încercări, una pe caz, cu minimum 61 s între
cereri și verdict independent pozitiv înaintea următoarei. La prima eroare,
429/403, timeout, abținere, rezultat incert ori verdict negativ: STOP global.
Fără retry, fallback sau apel de diagnostic. Rezervarea rămâne contabilizată;
numai recepția deja persistată poate fi recuperată, fără inferență nouă.
21.288 reprezintă rezerva de planificare, nu o măsurare a consumului real și nici
o dovadă de gratuitate. Orice risc de facturare oprește execuția.

În prezent toate aprobările live sunt false. Custodia privată așteaptă răspunsul
Dot la cererea publicată; revizuirea Work a separării publice este consemnată în
`reports/quality-009-custody-independent-review-20261203.json`. Fără aceste
condiții nu este corect să afirmăm că lipsește doar aprobarea inferenței.

## Politica opțională pentru permisiunea descoperită de primul caz

Implementarea offline este autorizată, inferența NU. Modul implicit `verified`
păstrează cerința `model_permissions_confirmed=true`. Noul mod explicit
`first-case-authority-receipt-v1` cere `first_case_permission_discovery_approved=true`
numai după aprobarea finală live, `model_permissions_confirmed=false` și
`evaluator_channel_verified=true`, pe lângă toate celelalte protecții.

Primul ID exact este q009-editorial-queue-v1; niciun warmup sau al patrulea apel.
La prima admitere `permission_receipt_sha256` este null. Revalidările din jurul
aceleiași rezervări nu permit replay. Eroarea/abținerea/protocolul invalid ori
modelul greșit blochează toate cazurile. Tentativa rămâne contabilizată.

Numai după răspunsul validat, persistat și ACK, `exam-status` poate oferi
`first_case_permission_evidence`, din autoritatea existentă. Pentru cazurile
următoare operatorul fixează `permission_receipt_sha256` la hashul întregii
recepții durabile. Hash inventat, lipsa recepției, ACK sau candidatului valid
blochează. Nu se transformă soldul necunoscut în cotă disponibilă. Acceptarea
primei cereri nu dovedește permisiuni viitoare sau reparația corectă.

Rezervarea cazului următor cere în continuare verdict independent pozitiv pe
candidatul exact, minimum 61 s și toate limitele existente. Lipsă/negativ/incert:
STOP, fără retry/fallback. Canalul privat este confirmat prin proba dus-întors Dot ↔ proprietar/operator,
consemnată în atestarea 152f6587 și revizuită independent ca dovadă de canal.
Nu există transport privat direct Work–Dot. Operatorul trebuie să transmită
fiecare candidat/recepție și să verifice verdictul în conversația originală.
Nu a fost transmis un verdict real către autoritatea Oracle.
Niciun flag live nu a fost activat și nicio operațiune Oracle nu a fost lansată.
