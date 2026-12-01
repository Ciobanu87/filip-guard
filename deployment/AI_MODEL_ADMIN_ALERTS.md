# Alerte administrator pentru motorul AI — 1 decembrie 2026

## Situație și implementare

Alertele model-specific nu existau: mecanismul de rutare era doar în development, iar monitorul existent primea incidente generale. E-mailurile DOWN/UP generale au fost confirmate anterior de proprietar; acest lucru nu confirmă livrarea noilor alerte. Nu s-au reluat acele verificări și nu s-au trimis e-mailuri/ping-uri reale în această etapă.

S-au reutilizat exclusiv `operations_events`, colectarea systemd din `operations_journal`, jurnalul privat `operations_alerting.Incidents`, timerul existent și transportul Healthchecks deja restricționat. Niciun serviciu, SMTP, cheie/API de management, model sau cost nou.

| Situație | Semnal independent | E-mail așteptat după configurarea canalului |
|---|---|---|
| 120B → 20B | verificarea „FILIP GUARD — 120B principal” devine DOWN | 120B indisponibil; rezervă selectată și răspuns validat |
| 20B → 120B | aceeași verificare revine UP | revenire la modelul principal |
| Ambele confirmate indisponibile | verificarea „FILIP GUARD — disponibilitate AI” devine DOWN | niciunul dintre modele disponibil |

Revenirea unui model după indisponibilitatea ambelor produce și recuperarea verificării de disponibilitate. Dacă 120B și ambele modele devin indisponibile simultan, pot exista două alerte distincte pentru cele două condiții, nu notificări repetate ale aceleiași condiții.

Două verificări independente sunt necesare: un check general deja DOWN nu generează o nouă tranziție DOWN pentru un incident diferit. Nu se trimit semnale UP false pentru a forța un e-mail. Incidentele generale AutoFix/rollback/backup rămân separate și nu sunt șterse/confirmate de schimbarea modelului.

## Legătura și deduplicarea

Routerul emite un eveniment allowlisted numai după răspunsul validat și confirmarea intenției în registru pentru modelul folosit. Indisponibilitatea ambelor se emite numai din cele două stări specifice, confirmate și proaspete, înainte de orice apel nou. Timeoutul, cota epuizată și starea necunoscută nu sunt convertite în disponibilitate sau recuperare.

`FG_OPERATOR_EVENTS=1` rămâne opțiunea existentă a runtime-ului, deja prevăzută în exemplul de configurare. Colectorul acceptă numai sursa fixă a routerului și păstrează tranzițiile într-o coadă în baza privată existentă `incidents.sqlite`. Nu salvează surse, patchuri, date client, chei sau Ping URL în eveniment. Cursorii recitiți, aceeași stare și evenimentele vechi nu regenerează notificări. Tranzițiile distincte dintre două tick-uri sunt păstrate, inclusiv după repornire; nu se pierde istoricul.

Confirmarea ingestiei marchează evenimentul livrat; dacă un transport eșuează, coada rămâne păstrată și heartbeat-ul monitorului nu este confirmat. Retransmiterea aceluiași semnal este idempotentă ca stare, nu un semnal UP/DOWN artificial. Restanțele sunt procesate incremental, maximum 5 tranziții per ciclu, cu confirmare individuală. Coada de minimum 21 de evenimente continuă după întrerupere și repornire; nu se șterge istoricul și nu se mai blochează la 20. Semnalele de heartbeat ale stării deja observate nu sunt probe de disponibilitate Groq și nu efectuează inferență.

## Configurare privată necesară înainte de activare

Implementarea și testele offline nu configurează contul extern și nu dovedesc livrarea e-mailului. Runtime-ul AI rămâne inactiv. Monitorul existent Oracle a fost actualizat izolat; nu s-au publicat URL-uri secrete. Configurația existentă fără alerte de modele rămâne acceptată dacă nu există evenimente de rutare. După apariția unui astfel de eveniment, absența canalelor nu este raportată fals ca livrare reușită.

În același cont Healthchecks Hobbyist gratuit sunt necesare două verificări dedicate cu integrarea e-mail a administratorului activă și notificările repetitive/reminderele dezactivate. Nu se activează SMS, WhatsApp, apeluri ori upgrade. Cu cele două verificări existente confirmate anterior ar rezulta patru; înaintea instalării se confirmă că întregul cont rămâne în limita gratuită și fără upgrade. Documentația oficială consultată la 1 decembrie 2026:

- https://healthchecks.io/pricing/ — Hobbyist: $0, maximum 20 verificări.
- https://healthchecks.io/docs/signaling_failures/ — semnal explicit `/fail`.
- https://healthchecks.io/docs/configuring_notifications/ — canalul e-mail și notificările de schimbare a stării.

În `/etc/filip-guard/healthchecks.json`, doar prin intrare privată pe Oracle, se poate adăuga opțional obiectul `ai_model_checks` cu exact:

- `primary_url`: Ping URL privat al verificării 120B;
- `availability_url`: Ping URL privat al verificării disponibilității AI;
- `free_plan_confirmed`, `email_channel_confirmed`, `reminders_disabled`: toate booleene `true`, numai după confirmarea efectivă a setărilor.

Cele patru URL-uri trebuie să fie distincte și să respecte restricția HTTPS `hc-ping.com`, fără redirect, port sau query. Nu se trimit URL-urile în chat sau GitHub. Noile opțiuni nu schimbă aprobarea de lansare, flagurile expected-state, recuperarea workerului, protecțiile SSH sau custodia cheilor. Monitorul a fost actualizat pe Oracle (run 46645379994, success); introducerea celor două URL-uri este încă necesară; nu se pretinde că administratorul primește deja aceste e-mailuri.

Validare locală: 14 teste noi de alerte, 96 teste țintite în total, toate reușite. Transportul extern este înlocuit cu un simulator de tranziții DOWN/UP. Testul integrat folosește modele simulate, trei schimburi validate și zero apeluri AI reale. Nu este dovadă de acceptare SMTP ori de livrare în inbox; dovada live generală precedentă rămâne păstrată.


Rezultatul CI precedent, a cărui notă finală a rămas nesalvată la întrerupere: commit `4df8098d5da40f76b4a23409fa71ff9346c1e9ac`, [run 46615082611](https://github.com/Ciobanu87/filip-guard/actions/runs/46615082611), completed/success, toate cele 7 joburi reușite; 1362 teste în jobul principal, inclusiv 14 de alerte, toate `ok`. Actualizarea de audit este documentată separat; nu reprezintă instalare pe Oracle sau confirmare de e-mail live.


Actualizare de pregătire: cele două verificări dedicate au fost create în contul Hobbyist existent, cu integrarea e-mail și fără remindere repetitive; 4/20 verificări, fără upgrade. Rămân „Never” până la o validare/runtime admis. Sursele și configurația Oracle se tratează separat; nu se declară e-mailuri livrate doar din crearea verificărilor.

Monitorul actualizat este instalat, timerul anterior este restabilit, iar configurația privată existentă este neschimbată. Cele două verificări noi sunt încă Never; nu se trimite un heartbeat fals pentru a simula validarea. Intrarea privată este pregătită în `deployment/ENTER_AI_ALERT_CHECKS_CLOUD_SHELL.sh`, cu SSH pin-uit și două prompturi ascunse, fără transferarea URL-urilor prin GitHub. Această etapă nu activează producția sau inferența.

Validarea finală a consolidării: commit `1cb88a5e2511d4e5914eba37209ef12a81b132cb`, CI 46647666603 success, 7/7 joburi, 1390 teste principale și 38 WordPress/MySQL. Rămâne necesară confirmarea e-mailurilor noilor canale după intrarea privată a URL-urilor; aceasta nu este substituită de testele simulate.

## Corecție pentru telefon: două intrări independente

Intrarea veche cu două prompturi în aceeași sesiune SSH este înlocuită pentru proprietar de procedura din `deployment/AI_ALERT_PRIVATE_ENTRY.md`: sesiune Cloud Shell tmux reatașabilă și salvare atomică root-only pe Oracle după fiecare URL. Primul URL rămâne în draft privat, fără schimbarea configurației live. Al doilea completează configurația numai după revalidarea protecțiilor; un răspuns pierdut poate fi reconciliat idempotent, fără suprascriere și fără inference/ping. Monitorul deja instalat nu se reinstalează. Configurarea efectivă a celor două valori nu este declarată finalizată până la răspunsul proprietarului.

Validarea corecției pentru deconectări: CI 46655222911 success, 7/7 joburi, 1403 teste principale, toate cele 13 teste noi reușite inclusiv tmux real. Nicio reinstalare pe Oracle și niciun apel AI sau ping nou în această etapă.
