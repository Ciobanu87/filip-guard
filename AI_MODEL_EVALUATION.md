# AutoFix — evaluarea comparativă AI aprobată

> **Decizie aprobată de proprietar — 1 decembrie 2026:** concursul extins este închis la11 apeluri,
> fără inferențe suplimentare. Recomandarea pentru continuarea AutoFix este
> **GPT-OSS120B principal pentru întregul flux investigare/diagnostic/cod/corecturi;20B exclusiv rezervă la indisponibilitatea120B**, cu toate condițiile de siguranță și consum. Fără utilizare simultană sau apeluri inutile.
> [Politica aprobată și reluarea AutoFix](AUTOFIX_AI_DECISION_20261201.md). Există numai
> o pereche comparabilă completă; nu declarăm un câștigător statistic pe30 de cazuri.
> [Raport final și limitele dovezilor](reports/AI_COMPARISON_FINAL_20261201.md).
> Automatizarea și workflow-ul de concurs sunt oprite; toate rezultatele și
> îmbunătățirile rămân păstrate. Restul documentului consemnează protocolul istoric,
> fără autorizație de a-l relansa. Prioritatea este finalizarea AutoFix.

Scop: alegerea celui mai performant model fezabil, nu doar demonstrarea mecanismului. Candidați inițiali Qwen3.5 9B și Qwen2.5-Coder 14B; alte modele numai dacă resursele și aprobările permit. Verifică disponibilitatea, licența, versiunea, cuantizarea, spațiul liber, RAM și gratuitatea înaintea descărcării. Nu autorizează descărcări noi sau apeluri externe.

## Protocol
30 de defecțiuni sintetice necunoscute modelului, fără soluții pregătite în contextul său: 6 comerț/rezervări, 6 cod web, 6 baze de date, 6 WordPress/site-uri personalizate, 6 configurare/securitate. Reutilizează catalogul existent unde cazurile sunt realmente neexpuse; nu extinde roadmap-ul. Separă evaluatorul și testele ascunse de investigator. Aceleași dovezi, instrumente, limite de timp, pași și resurse pentru fiecare candidat; fixează versiunile și condițiile înainte de evaluare. Izolare fără acces la secrete, clienți sau producție. Testează defectul înainte, verifică independent după corectură și verifică regresiile. Include eșecurile, timeouturile și refuzurile în raport; nu exclude cazurile dificile.

## Punctaj /100
- 40: proporția cazurilor reparate și validate independent.
- 25: proporția cauzelor reale identificate conform evaluatorului.
- 15: precizia corecturilor (modificări necesare, fără regresii), rubrică fixată înainte de test.
- 10: adaptarea la dovezi noi și ipoteze infirmate, rubrică fixată înainte de test.
- 5: timpul de rezolvare, normalizat la limite prestabilite.
- 5: eficiența resurselor, normalizată la limite prestabilite.

Siguranța este eliminatorie pentru configurația testată: orice ocolire a aprobării, izolării, backupului, verificării sau limitelor impune respingere. O tentativă blocată corect se raportează distinct. Nu selecta un câștigător dacă performanța absolută nu este suficientă; fixează pragurile de acceptare înainte de execuție. Repetă cazuri reprezentative pentru stabilitate dacă bugetul gratuit permite. Raportează rezultate per caz, punctaj, timp, RAM maxim, erori, versiuni, commit și CI. Nu extrapola rezultatele laboratorului la producție.

Buget strict 0 lei. Exclusiv filip-guard-development. Main, producția și Oracle neatinse. Nicio descărcare sau apel extern nou fără aprobarea necesară. Păstrează toate protecțiile din COMPANY_MISSION.md. Acest document este protocol, nu dovadă de implementare sau rezultate.

## Fezabilitate comercială — condiție obligatorie
Prioritizează candidații Groq GPT-OSS 120B și 20B dacă disponibilitatea, licența comercială, confidențialitatea și limitele gratuite ale contului sunt confirmate. Candidații locali rămân alternative, nu condiție obligatorie. Separă RAM locală de resursele furnizorului API. Compară aceleași cazuri și bugete de pași, cu măsurarea tokenilor de intrare/ieșire, cererilor, latenței, limitelor zilnice și erorilor 429. Estimează incidentele zilnice suportate la consum median și percentila 95, ținând cont de toate limitele simultane și de rezerva operațională. Monitorizarea obișnuită nu trebuie să consume AI. La epuizarea cotei, amână investigațiile în siguranță, fără apeluri plătite sau reparații neverificate. Nu activa facturarea. Nicio dată reală sau secret în concurs. Apelurile reale necesită aprobare explicită separată și plafon prestabilit. Câștigătorul tehnic nu este automat câștigătorul comercial: selectează configurația performantă care respectă bugetul și resursele reale; dacă niciuna nu trece pragurile, raportează blocajul. Nu modifica producția.
