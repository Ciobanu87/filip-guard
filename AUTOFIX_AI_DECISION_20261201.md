# Decizie aprobată: motorul AI pentru AutoFix — 1 decembrie 2026

Decizie explicită a proprietarului, obligatorie pentru continuarea dezvoltării:
- GPT-OSS 120B este modelul principal pentru investigare, diagnosticare, analiza codului și generarea reparațiilor.
- GPT-OSS 20B este exclusiv rezervă pentru indisponibilitatea lui 120B. Nu este verificator obligatoriu, al doilea investigator implicit sau alternativă pentru un patch respins.
- Niciun apel simultan și nicio dublare inutilă a cererilor. Rezerva necesită toate controalele existente de autorizare, gratuitate, consum și siguranță.
- Un timeout/răspuns pierdut nu dovedește că apelul principal nu a fost executat; rezultatul incert rămâne blocat și se recuperează din jurnal. Nu se trimite aceeași investigație rezervei cât timp primul rezultat este incert.
- Epuizarea cotei comune, facturarea, problema de credențiale/autorizare sau incidentul furnizorului comun nu autorizează ocolirea prin 20B. În lipsa dovezilor că rezerva este sigură și admisibilă, se amână.
- Niciun model nu aprobă, aplică ori validează singur intervenția. Aprobarea explicită, izolarea, backupul criptat verificat, verificarea independentă, rollbackul și protejarea tranzacțiilor rămân obligatorii.

Concursul este definitiv închis la 11 apeluri. Nu se mai fac comparații, calificări sau teste suplimentare de concurs și nu se reutilizează plafonul istoric 182. Toate rezultatele, intențiile, receptele și îmbunătățirile sunt păstrate.

Aceasta este decizia de utilizare; nu dovedește activarea unui provider în motorul generic, nu schimbă AI Advisor existent ori producția și nu declară capacitate generală demonstrată din eșantionul redus.

## Revenire la finalizarea AutoFix

Priorități: calitatea reparațiilor, siguranța, stabilitatea, pregătirea pentru 100 de site-uri active. Se continuă exclusiv planul și consolidările aprobate, fără module/funcționalități noi, fără modificări inutile de arhitectură și fără reluarea validărilor finalizate.

Progresul confirmat păstrat:
- Pilotul WordPress privat Oracle a trecut cele 9 teste aprobate; nu se reexecută pentru acest pas.
- Coordonarea read-only a fost deja verificată pe 10/25/50/100 site-uri simulate cu 50 claimants; nu este certificat hardware Oracle sau dovadă de 50 reparații simultane.
- Monitorizarea read-only rămâne separată de execuția AutoFix; nu se atașează AI/credențiale/reparații acelui worker pentru a ascunde lipsa unui dispatcher de reparații.

Corecție aplicată: închiderea ocolirii unei intervenții incerte printr-un plan nou pentru aceeași resursă în CommonAutoFix. Verificarea și revendicarea se fac într-o singură tranzacție SQLite înainte de backup. Resursele independente rămân admisibile; istoricul și stările incerte nu se șterg. Este o completare a blocării existente, nu un serviciu ori modul nou.

Pregătirea pentru 100 de site-uri rămâne o condiție de lansare: site-uri active nu înseamnă 100 reparații simultane. Capacitatea reală Oracle, consumul CPU/RAM și latențele necesită măsurătorile aprobate din plan; nici testul cu 100 resurse dintr-un adaptor izolat, nici concursul nu le înlocuiesc. Nu se declară lansarea pregătită doar din numărul testelor.

Buget 0 lei. Exclusiv filip-guard-development. Main și producția neatinse. Nicio inferență sau schimbare Oracle nouă este necesară pentru această corecție; CI rulează fără chei/furnizor AI.

## Validare confirmată

Commit tehnic: `bc7a5987db062bd503a32f86d7c9d455df90bad7`.
[GitHub Actions — run 46608330923](https://github.com/Ciobanu87/filip-guard/actions/runs/46608330923): completed/success, toate cele 7 joburi reușite. Jobul principal a rulat 1324 teste; cele 5 teste noi din `test_common_autofix_resource_admission.py` sunt confirmate individual `ok`.

Acoperire nouă: stări active/incerte păstrate, două planuri concurente pentru aceeași resursă, schimbarea versiunii adaptorului, eroare cunoscută de backup înainte de scriere și izolarea a 100 resurse sintetice (una blocată, celelalte 99 aplicate secvențial). Nu este un benchmark de 100 site-uri sau de execuție paralelă Oracle. Validarea nu a reluat concursul, calificările ori apelurile AI.

## Selecție automată principal / rezervă — implementare offline

La verificarea din 1 decembrie, selecția automată și revenirea nu existau: decizia era documentată, iar motorul generic admitea doar modelul local sau schimbul de răspunsuri deja admis separat. AI Advisor Qwen este un contract separat și nu a fost modificat.

`code_investigator.PrimaryReserveInvestigationExchange` completează acum punctul existent `InvestigationLoop(reviewed_exchange=...)`, fără un serviciu, SDK, endpoint sau acces nou la chei:

- Preferă întotdeauna `openai/gpt-oss-120b`. Alege `openai/gpt-oss-20b` numai când sursa de stare de încredere confirmă indisponibilitatea specifică lui 120B și disponibilitatea rezervei. Revine automat la 120B pentru următoarea cerere utilă când aceeași sursă confirmă recuperarea. Nu întrerupe cererea în curs.
- Folosește exclusiv informații de disponibilitate deja colectate, cu identitate și valabilitate de maximum 300 secunde. Nu efectuează health checks, ping-uri, sondări AI sau calificări. Starea necunoscută/expirată blochează; expirarea unui timer nu dovedește recuperarea și nu reprezintă resetarea unei cote Groq. Disponibilitatea este furnizată de un callback intern de încredere, nu de textul unui model sau de client.
- Înaintea fiecărei selecții/executări cere confirmări stricte pentru autorizare, cont gratuit fără facturare, consimțământ și consum admis. Callbackul de siguranță este read-only. Callbackul de execuție este brokerul deja admis separat și trebuie să păstreze rezervarea tokenilor și registrul Oracle; rutarea nu îi poate acorda drepturi sau ocoli refuzul lui.
- Păstrează limitele comune pentru ambele modele în registrul existent `advisor_requests` / `advisor_budget` și respectă blocările `advisor_provider_cooldown`. Nu creează sau reinițializează un registru lipsă. Rezervă intenția înainte de execuție, atomic SQLite, cu identitate independentă de model și protecție la schimbarea sesiunii aceluiași proprietar. Limita implicită existentă de 8 apeluri este o limită internă suplimentară, nu cota Groq și nu plafonul concursului. Contoarele conservative ale zilei curente și precedente sunt păstrate, inclusiv încercările fără rânduri complete.
- Un singur apel poate fi activ. Un rezultat incert rămâne `pending`, fără expirare automată operativă, și blochează inclusiv adaptoarele existente care consultă registrul. Timeout, HTTP 400/401/429/503, răspuns invalid, refuz al brokerului ori retragerea autorizării nu declanșează reîncercare/failover. Rezervarea și consumul conservator rămân păstrate. Recuperarea unei incertitudini necesită dovada din registrul autoritativ; această modificare nu adaugă recuperare automată.
- Revalidarea hashului cererii și validatorul local complet rămân obligatorii. Bucla cere profilul măsurat al laboratorului. Un patch respins sau eșecul verificării independente nu selectează automat rezerva. Nicio selecție nu autorizează aplicarea unei reparații.

Aceasta este implementarea punctului de rutare din development, nu activarea unui serviciu în Oracle/producție. Nu se inventează o sursă live de disponibilitate sau un broker autorizat dacă acestea lipsesc; integrarea runtime trebuie să furnizeze callbackurile existente de încredere și altfel rămâne blocată. Concursul rămâne închis, cu toate rezultatele și apelurile păstrate. Nu s-au schimbat schema JSON, pachetul concursului, cheia, jurnalul Oracle sau infrastructura.

Validare locală offline: 21 teste noi de rutare, 58 teste țintite în total, toate reușite; transporturile AI/rețea sunt blocate explicit în noile teste. Sunt acoperite selecția 120B → 20B → 120B, reporniri, concurență, deduplicare, cote comune, limite conservative peste miezul nopții, autorizare retrasă, erori ale furnizorului, incertitudini, profilul laboratorului, validatorul local și verificarea independentă. Nu este dovadă de inferență reală sau capacitate pentru 100 site-uri.


Validarea CI inițială a depistat o problemă independentă în bootstrapul WordPress: URL-ul fix al release-ului WP-CLI a returnat HTTP 618 `jwt:expired`, înaintea testelor WordPress. Descărcarea folosește acum un identificator unic de cerere pentru același URL oficial fix, evitând redirecționările semnate expirate din cache. SHA-256, versiunea și calea rămân identice; fără mirror sau retry. Trei teste offline verifică descărcarea validată, respingerea conținutului alterat și lipsa unei reîncercări la HTTP 618. În plus, răspunsul validat al routerului este detașat înaintea callbackurilor ulterioare, pentru a împiedica mutarea patchului printr-o referință păstrată de provider.


CI a identificat și o cuplare veche: testul de reproducibilitate al lansatorului concursului compara arhiva aprobată cu modulele AutoFix curente. După închiderea concursului, evoluția normală a motorului produce legitim un pachet diferit. Testul verifică acum reproducibilitatea folosind sursele istorice arhivate și un pin explicit al hashului original `61b4c0f3ead6b80676760af724dd06d29685f4dfe76201e26f0987103a5e1481`. Verificarea criptografică a pachetului, manifestului și lansatorului izolat rămâne activă. Pachetul publicat, hashurile, corpusul și protocoalele concursului nu au fost regenerate sau modificate; nicio calificare/inferență nu a fost reluată.


Validare CI finală confirmată pentru `4d24f1c9aa164ec8552a767906d8d9cfa694633f`: [run 46612918370](https://github.com/Ciobanu87/filip-guard/actions/runs/46612918370), completed/success, toate cele 7 joburi reușite; jobul principal: 1348 teste, inclusiv cele 21 de rutare și cele 3 de bootstrap. Cele 58 teste țintite au trecut și local. Nicio inferență reală, acces la cheia Oracle, modificare de jurnal Oracle, activare runtime sau modificare main/producție. Rutarea este disponibilă în motorul development prin interfața existentă; nu este declarată activă pe server fără brokerul admis și starea de disponibilitate de încredere.
