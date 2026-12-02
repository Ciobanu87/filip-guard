# Probe practice WordPress și WooCommerce

Patru probe practice au trecut în două rulări. Nu sunt patru reparații noi și nu închid automat scenariile originale. Catalogul rămâne 85/100, 15 deschise.

## Pachetul WordPress

CI 46921886835 la d6680a1: cele două teste Hello Dolly au trecut; rularea în ansamblu a eșuat la cele două teste WooCommerce. Surse oficiale fixate la ac5013c (1.6) și 65323b9 (1.7.2), pachetul complet hello.php + readme.txt. WordPress real a încărcat pluginul și a verificat versiunea și comportamentul CSS pentru editor. Preflight pe instalare distinctă, aprobare explicită, backup criptat al întregului manifest cu readback, schimb atomic al directorului complet, verificare independentă și rollback forțat au trecut. Un articol creat după backup a rămas păstrat. Nu se atribuie o vulnerabilitate versiunii 1.6. Adaptorul fix de pachet este exclusiv în scriptul de test, fără integrare de produs sau suport live.

## Handlerul WooCommerce și serviciul HTTP local

CI 46922499666 la 2b0ef90: două teste trecute, zero erori/eșecuri, 57,444 s. Comenzi WooCommerce sintetice reale, jurnal MySQL și efecte persistente în SQLite prin HTTP pe loopback. Handlerul defect produce duplicate; corectura revizuită folosește o cheie stabilă și reconciliere prin status după pierderea răspunsului. Serviciul este oprit și repornit; apelurile din procese PHP noi păstrează un singur efect. Preflight separat, aprobare explicită, backup criptat verificat al sursei, aplicare condiționată, verificare independentă, rollback forțat și păstrarea comenzilor au trecut. Rollbackul sursei nu inversează efectul deja produs în serviciu și nu șterge istoricul.

Handlerul este apelat prin WP-CLI: nu este proba unui endpoint public autentificat de plată. Serviciul local are un contract definit de test; nu este un procesator comercial. Nu se declară expediere/debit real, integrare comercială validată, rezistență generală la atacuri sau suport live WooCommerce.

## Eșec păstrat și reluare limitată

Prima rulare a blocat endpointul loopback prin WP_HTTP_BLOCK_EXTERNAL. Fixture-ul corectat păstrează acea setare, admite 127.0.0.1 și refuză prin filtru orice URL în afara portului/căilor exacte ale serviciului temporar. S-au reluat numai cele două teste WooCommerce eșuate. Codul probelor de pachet WordPress este neschimbat, verificat prin comparație AST; nu s-au repetat probele deja trecute. Local au trecut și schimbul atomic/revenirea directorului, respectiv HTTP cu pierdere ACK, repornire și deduplicare; acestea nu sunt substituite probelor WordPress din CI.

Manifestul și lista de blocaje includ acum aceste dovezi suplimentare, fără creșterea totalului. Nu s-au efectuat apeluri AI/B2/SMTP sau operațiuni Oracle/main/producție. Buget 0 lei. Dovezile exacte și limitele sunt în reports/practical-repair-results-20261202.json.
