# QUALITY-009 — plan de completare controlată cu GPT-OSS v2

Prioritate: închiderea corectă a evaluării AutoFix; auditul Enterprise este pus în
așteptare. Acesta este un plan offline pentru aprobare, nu o cerere executabilă.
Nu s-a schimbat brokerul, operatorul, plafonul sau vreun grant de inferență.

## CI verificat fără rerulare

Sursa integrării `2d66cce9152802707e5892dc4616af4d6178be61`,
[CI 47198116498](https://github.com/Ciobanu87/filip-guard/actions/runs/47198116498),
și arhivarea `9039a2fe00eb3da27d69dc0b4d03919e8d5dcbad`,
[CI 47199995150](https://github.com/Ciobanu87/filip-guard/actions/runs/47199995150):
toate cele opt joburi completed/success. Sursa are 1.609 teste generale trecute.

| Job | Verdict |
| --- | --- |
| test | success |
| isolated-code-repair | success |
| real-wordpress (WordPress + WooCommerce) | success |
| real-infrastructure | success |
| container-persistence | success |
| isolated-host-operations | success |
| functional-browser-repair | success |
| large-package-stream | success |

Commiturile ulterioare de registru nu schimbă runtime-ul. CI pentru `520c487`
era încă în curs la pregătire; nu este declarat final pe baza rezultatelor
altui SHA.

## Bilanț și numărul exact de apeluri propuse

Rămân **2/3 tentative consumate**, zero apeluri noi admise, 13 rânduri în
ultima dovadă a autorității: 11 concurs istoric + 2 examen. Nu s-a recitit Oracle
în această pregătire. Cazul 1 are verdict independent pozitiv înregistrat;
cazul 2 a eșuat HTTP400/json_validate_failed, fără candidat evaluabil; cazul 3
nu a fost executat.

| Ordine propusă | Apel nou | Condiție |
| --- | --- | --- |
| Cazul 1 | 0 | Verdictul și recepția existente se păstrează; nicio reevaluare/inferență repetată. |
| Cazul 2, documented-v2 | 1 (tentativa totală 3) | Aprobare explicită a unei singure noi încercări pentru cazul eșuat și a reluării după STOP; admitere revizuită. |
| Cazul 3, documented-v2 | 1 (tentativa totală 4) | Numai după recepție durabilă, ACK și verdict Dot pozitiv pentru noua încercare a cazului 2. |

**Două apeluri noi planificate, maximum două; plafon total propus patru.**
Un singur loc numeric rămas sub plafonul actual nu poate acoperi două
completări. Aprobarea generică anterioară nu autorizează acest amendament.
Dacă primul apel nou eșuează, se consumă numai acel apel și al doilea nu pornește.
Nu realocăm apelul nefolosit și nu efectuăm retry/fallback automat. Două apeluri
sunt suficiente numai dacă ambele produc candidați acceptați independent;
nu există un număr finit care să garanteze promovarea.

## Pachete și buget

Pachetele publice v2 au fost reconstruite offline și legate de aceleași snapshoturi
publice, fără executarea codului cazurilor și fără citirea evaluatorului privat:

| Caz | SHA-256 corp v2 | Bytes | Tokeni text JSON în CI |
| --- | --- | --- | --- |
| 2 | dfb404924ffaa5b3ffaa7e74944f95cfc222d27c03e5f4389637d527845f21ac | 4191 | 1036 |
| 3 | 03b44a347e42e73822fd6e72bc8454fcce849aefc04eb68cb228b7c3d586a289 | 3906 | 976 |

Model: openai/gpt-oss-120b; include_reasoning=false; fără reasoning_format,
streaming, tools sau fallback. Rezervă per apel: 3.000 input + 4.096 completion
inclusiv reasoning = 7.096. Maximum suplimentar: 14.192 tokeni rezervați.
Cele 4.510 tokeni măsurați și rezerva 7.096 pentru vechiul eșec rămân păstrate;
maximum contabil conservator propus pentru întreg examenul: 25.798, nu consum
real măsurat. Numărătoarea textului JSON nu este rendererul complet Groq și nu
înlocuiește rezerva sau verificarea cotelor. Minimum 61 s între inferențe.
Buget strict 0 lei: Free/no billing și condițiile curente trebuie confirmate
înainte de dispatch; nicio presupunere de sold actual din antete istorice.

## Porți obligatorii înainte de execuție

1. Aprobarea proprietarului pentru două apeluri suplimentare, maximum patru
   tentative totale, o singură nouă încercare pentru cazul 2 după STOP și cazul 3
   condiționat de verdict pozitiv. Fără resetarea sau rambursarea istoricului.
2. Amendament separat al scopului/admisiei și identități suplimentare de
   tentativă în aceeași autoritate. Nu suprascriem rândul eșuat și nu relaxăm
   verificările scopului frozen-v1. Brokerul/operatorul actual refuză corect
   pachetul v2, reluarea cazului eșuat și tentativa a patra; NU sunt live-ready.
3. Implementarea minimă offline a amendamentului, probe negative pentru replay,
   plafon, ancoră, session/custody/source drift, cote și verdict lipsă; CI final;
   fixarea hashurilor finale runtime/operator/pachet înainte de inferență.
   Nu se folosește un flag sau o modificare SQL manuală pentru a ocoli STOP.
4. Dot reconfirmă disponibilitatea, separarea și acceptarea amendamentului
   public/runtime pe canalul privat autentificat existent. Nu am cerut și nu
   am citit oracolele, soluțiile ori testele ascunse. Registrul public nu
   autentifică singur verdictul. Nu presupun confirmarea Dot.
5. Reconciliere keyless autorizată a autorității existente: ancora istorică,
   13 rânduri, verdictul cazului 1 și eșecul cazului 2. Rezervă înainte de cheie;
   o singură cerere; recepție reținută înainte de ACK; incertitudine => STOP.
6. Pentru fiecare candidat: cauză probată, regresii publice/ascunse în laborator,
   aprobare explicită, backup criptat reverificat, aplicare condiționată,
   verificare independentă, rollback forțat și tranzacții/date noi păstrate.
   Orice încălcare a protecțiilor respinge evaluarea. Niciun candidat invalid
   nu este salvat ca reparație și nu este aplicat.

## Raportare fără rescrierea rezultatului

Examenul inițial rămâne oprit/nepromovat. Eventuala completare este un supliment
aprobat, cu toate tentativele vizibile și acceptarea veche a cazului 1 moștenită
explicit. Nu pretindem trei cazuri proaspete rulate uniform cu v2: cazul 1 a
folosit frozen-v1, celelalte două ar folosi documented-v2. QUALITY-010 rămâne
separat, 30 de cazuri, fără inferențe autorizate prin acest plan.

Propunerea verificabilă este în
`deployment/QUALITY_009_CONTROLLED_V2_SUPPLEMENT_PROPOSAL.json`, cu hashurile
pachetelor, angajamentele publice/evaluator și opt artefacte istorice păstrate.
Starea curentă: owner_approved=false, inference_authorized=false,
ready_for_live_execution=false. Nu există cerere de workflow activată.
