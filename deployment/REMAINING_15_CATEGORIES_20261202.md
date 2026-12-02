> Checkpoint actual ulterior: **86/100, 14 rămase**, după validarea WP-008 în CI. Vezi `deployment/REMAINING_14_20261202.md`. Clasificarea și rezultatele de mai jos păstrează istoricul anterior.

# Cele 15 scenarii — trei categorii de continuare

**85/100 reparații demonstrate; 15 deschise.** Clasificarea privește următoarea validare permisă. Categoria 1 permite validări parțiale ale protecțiilor cu date sintetice, nu finalizarea scenariilor originale. Pentru acceptarea integrală sunt necesare ulterior artefactele incidentului.

| Categoria | Caz | Limita / intrarea lipsă |
|---|---|---|
| 1 | WOO-005 | Handler/plugin și contract de eveniment/fulfillment, exemple sintetice și sandbox autorizat fără tranzacții reale. |
| 1 | OPS-007 | Dovezi de incident/cronologie, copie izolată și baseline curat; autorizare criminalistică pe resursele afectate. |
| 1 | PLATFORM-006 | Schema înainte/după, migrare revizuită, date sintetice și contract de recuperare granulară. |
| 1 | PLATFORM-008 | Config consumer/coadă și contract de idempotency/ACK; fixture fidel ori staging existent. |
| 2 | WP-008 | Pachet/versiuni și profil de plugin autorizat; nu acces la producție pentru un laborator. |
| 2 | OPS-006 | Identificarea furnizorului și rotație/revocare autorizată, plus traseu de plan care nu copiază secretul reutilizabil. |
| 2 | PLATFORM-001 | Theme bundle/scopuri și magazin de dezvoltare autorizat; niciun acces production implicit. |
| 2 | PLATFORM-003 | Export/mapping și payloaduri sintetice cu câmpul cerut, acces staging autorizat. |
| 2 | PLATFORM-004 | Regula/exportul și destinația autorizată; staging sau metodă de aplicare admisă. |
| 2 | PLATFORM-005 | Snapshot/pachet revizuit și matricea de compatibilitate a modulului în laborator. |
| 2 | PLATFORM-007 | Profil Magento/cache și chei/tags autorizate, catalog sintetic compatibil. |
| 3 | OPS-008 | Dovada incidentului furnizorului și confirmarea recuperării ori schimbare DNS autorizată distinct. |
| 3 | PLATFORM-002 | Dovadă de capabilitate efectivă și extensie/sandbox autorizată; dacă nu există, limită nereparabilă în buget zero. |
| 3 | PLATFORM-009 | Recuperare confirmată de furnizor; nu se cere proprietarului o permisiune care nu poate crea acea capabilitate. |
| 3 | PLATFORM-010 | Stare/recipise ale procesatorului și flux de reconciliere autorizat; niciun cost sau debit nou. |

## 1. Validări locale executate

Patru teste noi trecute în 0,026 s, fără reexecutarea suitei istorice. Se reutilizează motorul CommonAutoFix, jurnale SQLite temporare private și stocarea criptată simulată existentă. Nicio funcționalitate de produs nouă.

- OPS-007: invalidarea dovezii independente după backup oprește scrierea; după repornire, revizuirea nu autorizează reluarea. Flagul este injectat de test, fără analiză criminalistică sau certificarea unui backup curat.
- PLATFORM-006: apariția unui marcaj sintetic după backup invalidează recuperarea sigură și oprește scrierea. Marcajul este într-o listă Python, nu este o tranzacție PrestaShop sau o migrare reală.
- WOO-005 și PLATFORM-008: un efect simulat este urmat de pierderea răspunsului; rezultatul rămâne incert după repornire și un al doilea plan aprobat nu poate ocoli blocarea resursei. Efectul este într-o listă Python; nu există apel fulfillment, plată sau broker Magento.

Acestea sunt validări ale protecțiilor comune, nu patru reparații noi. Nu dovedesc idempotența unui furnizor, recuperarea unei migrări comerciale sau curățenia unui backup. Sursa și rezultatele sunt în reports/remaining-three-categories-20261202.json.

## 2. Artefacte existente / decizie de scop

Pentru cele șapte cazuri, următoarea analiză utilă cere pachete, exporturi, profile sau configurații existente și sanitizate. Nu sunt necesare secrete în chat/Git sau acces la producție. Primirea artefactelor permite analiză offline; nu autorizează automat un adaptor nou sau aplicare live. WP-008 poate folosi un pachet oficial identificat, dar nu se inventează pluginul ori versiunea vulnerabilă. OPS-006 cere suplimentar un traseu sigur de referință/revocare, care nu este implementat generic.

## 3. Dependențe externe

OPS-008, PLATFORM-009 și PLATFORM-010 necesită dovezi/reconciliere/recuperare la furnizor. PLATFORM-002 depinde de capabilitățile efective ale platformei/planului; dacă personalizarea nu este permisă, o aprobare locală nu schimbă această limită. Nu se presupune că orice caz necesită contactarea suportului; dovada oficială poate fi suficientă pentru diagnostic, dar nu se numără drept reparație executată de FILIP.

## Continuitate

Testele noi consolidează lucrările aprobate privind rezultatul incert, izolarea recuperării și prevenirea intervențiilor duplicate. Corectura backup EOF din 252ec64 are deja CI 7/7 și nu a fost retestată local. Examenul AI rămâne neexecutat. Codul de produs este neschimbat; CI pentru testele noi se permite fără skip ci. Main, producția, Oracle și apelurile AI/B2/SMTP rămân neatinse; buget 0 lei.


## Priorități WP-008 / WOO-005 și integritatea recuperării

Cinci teste noi au trecut: pachete trunchiate/hash greșit respinse înainte de activare/extragere, 16 inserări concurente pentru aceeași recipisă locală (exact una acceptată), revizii invalide refuzate înainte de citire/CAS și revizie validă păstrată la redeschidere. S-a corectat punctual adaptorul SQLite settings: versiunile 0, negative, text și fracționare nu mai pot produce snapshot de încredere. Testul nou eșua anterior în patru subcazuri. Cinci regresii ale adaptorului modificat au trecut, inclusiv rollback cu păstrarea tranzacțiilor noi; această reluare punctuală este justificată de schimbarea codului.

WP-008 folosește exclusiv poarta de integritate a installerului fixture WooCommerce existent și arhive invalide sintetice. Nu demonstrează actualizarea unui plugin vulnerabil. WOO-005 probează SQLite local, fără webhook WooCommerce sau fulfillment extern. Recuperarea privește setări SQLite, nu migrare PrestaShop. Nu există validare Magento nouă; proba anterioară de coadă simulată este păstrată fără repetare. Toate cele 15 cazuri rămân deschise, total 85/100. Dovezi și limite: reports/priority-local-validation-20261202.json. Fără costuri sau operațiuni Oracle/producție/AI/B2/SMTP.
