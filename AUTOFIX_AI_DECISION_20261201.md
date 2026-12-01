# Decizie aprobată: motorul AI pentru AutoFix — 1 decembrie 2026

Decizie explicită a proprietarului, obligatorie pentru continuarea dezvoltării:
- GPT-OSS120B este modelul principal pentru investigare, diagnosticare, analiza codului și generarea reparațiilor.
- GPT-OSS20B este exclusiv rezervă pentru indisponibilitatea lui120B. Nu este verificator obligatoriu, al doilea investigator implicit sau alternativă pentru un patch respins.
- Niciun apel simultan și nicio dublare inutilă a cererilor. Rezerva necesită toate controalele existente de autorizare, gratuitate, consum și siguranță.
- Un timeout/răspuns pierdut nu dovedește că apelul principal nu a fost executat; rezultatul incert rămâne blocat și se recuperează din jurnal. Nu se trimite aceeași investigație rezervei cât timp primul rezultat este incert.
- Epuizarea cotei comune, facturarea, problema de credențiale/autorizare sau incidentul furnizorului comun nu autorizează ocolirea prin20B. În lipsa dovezilor că rezerva este sigură și admisibilă, se amână.
- Niciun model nu aprobă, aplică ori validează singur intervenția. Aprobarea explicită, izolarea, backupul criptat verificat, verificarea independentă, rollbackul și protejarea tranzacțiilor rămân obligatorii.

Concursul este definitiv închis la11 apeluri. Nu se mai fac comparații, calificări sau teste suplimentare de concurs și nu se reutilizează plafonul istoric182. Toate rezultatele, intențiile, receptele și îmbunătățirile sunt păstrate.

Aceasta este decizia de utilizare; nu dovedește activarea unui provider în motorul generic, nu schimbă AI Advisor existent ori producția și nu declară capacitate generală demonstrată din eșantionul redus.

## Revenire la finalizarea AutoFix

Priorități: calitatea reparațiilor, siguranța, stabilitatea, pregătirea pentru100 de site-uri active. Se continuă exclusiv planul și consolidările aprobate, fără module/funcționalități noi, fără modificări inutile de arhitectură și fără reluarea validărilor finalizate.

Progresul confirmat păstrat:
- Pilotul WordPress privat Oracle a trecut cele9 teste aprobate; nu se reexecută pentru acest pas.
- Coordonarea read-only a fost deja verificată pe10/25/50/100 site-uri simulate cu50 claimants; nu este certificat hardware Oracle sau dovadă de50 reparații simultane.
- Monitorizarea read-only rămâne separată de execuția AutoFix; nu se atașează AI/credenciale/reparații acelui worker pentru a ascunde lipsa unui dispatcher de reparații.

Următorul pas concret: închiderea ocolirii unei intervenții incerte printr-un plan nou pentru aceeași resursă în CommonAutoFix. Verificarea și revendicarea se fac într-o singură tranzacție SQLite înainte de backup. Resursele independente rămân admisibile; istoricul și stările incerte nu se șterg. Este o completare a blocării existente, nu un serviciu ori modul nou.

Pregătirea100 de site-uri rămâne o condiție de lansare: site-uri active nu înseamnă100 reparații simultane. Capacitatea reală Oracle, consumul CPU/RAM și latențele necesită măsurătorile aprobate din plan; nici testul cu100 resurse dintr-un adaptor izolat, nici concursul nu le înlocuiesc. Nu se declară lansarea pregătită doar din numărul testelor.

Buget0 lei. Exclusiv filip-guard-development. Main și producția neatinse. Nicio inferență sau schimbare Oracle nouă este necesară pentru această corecție; CI rulează fără chei/furnizor AI.
