# Remedierea constatărilor Dot și pregătirea diagnostică

Bază independentă: cd918e5f/05fd3b9, `reports/quality-009-dot-object-profile-review-20261204.json`. Fără inferență sau operațiuni Oracle; bilanț3/4, STOP. Cazul1 nu este repetat și cele2 eșecuri ale cazului2 nu sunt șterse.

## DOT-OBJECT-01 — metadate

`validate_chat_metadata` verifică un singur obiect `chat.completion`, un choice cu index de tip int exact0 (bool nu este int admis), text assistant și completare stop. Refuză componente non-text/non-null audio, reasoning neașteptat, tool/function/refusal, câmpuri neprevăzute și logprobs nesolicitat. Ambele profile folosesc aceeași politică înainte de validarea structurală/semantică existentă.

Politica opționalelor este explicită: id și fingerprint ASCII limitate, created întreg nenegativ, tier din lista documentată, x_groq cu id/seed tipizate, timpi finiți limitați și token-details de tip întreg în limitele numărului principal. Proprietățile opționale cunoscute pot lipsi; fingerprint/tier pot fi null, audio/reasoning/tool/function/refusal numai absente/null, annotations absente/null/listă goală. Proprietăți sau tipuri noi necesită review, nu acceptare tacită. Usage principal rămâne obligatoriu, coerent, limitat3000/4096. Exemplele structurale noi includ cele4 contraexemple Dot și tipuri opționale invalide; metadate cunoscute inofensive sunt acceptate explicit, fără autoritate.

Documentație verificată: https://console.groq.com/docs/api-reference . Nu este adoptat un SDK, retry sau fallback.

## DOT-OBJECT-02 — legarea recepției

Un rezultat offline rămâne neautentificat. `quality_object_diagnostic.verify_stored_receipt` nu promovează etichete de profil și nu creează recepții: citește doar jurnalul privat indicat de operator, cu permisiuni/owner/nlink verificate, SQLite mode=ro/query_only. Cere o ancoră de istoric păstrată independent de raportul revendicat. Verifică manifestul,14 rânduri istorice și noua tentativă exactă, starea received/complete, hashul corpului rezervat, usage și recepția efectivă din response_store cu checksum.

Snapshotul de istoric include toate tabelele autorității, inclusiv recepții/diagnostice/verdicturi originale, excluzând doar slotul nou exact; nu este doar un număr de apeluri. Bindingul include scope/profil/hash corp/hash cerere/model/caz/turn, ancora anterioară, digestul răspunsului efectiv și nonce-ul schimbului. Digestul raportului leagă origin+candidate+usage și trebuie să coincidă cu calls.response_digest. Candidatul trece din nou validatorul local înainte de a ieși din această verificare. Raport lipsă, modificat, profil greșit, istoric modificat, alt slot/model, usage incoerent sau jurnal nesigur sunt refuzate. Citirea nu scrie, nu rezervă și nu ACK-uiește.

Această funcție verifică proveniența durabilă față de jurnalul privat ales și ancora operatorului; nu autentifică retrospectiv TLS și nu face un jurnal fabricat de un apelant neîncrezut o autoritate originală. Un viitor emitent live trebuie să captureze bindingul în același proces cu exchange-ul TLS verificat și rezervarea în autoritatea ORIGINALĂ, înainte de publicare/ACK. Nu există acel emitent sau o rută Object live în acest commit. Testele folosesc un jurnal SQLite privat sintetic cu aceeași structură relevantă și nu reprezintă o migrare/admitere reală pentru turn3.

## DOT-OBJECT-03 — scop120B

API-ul offline generic rămâne explicit reutilizabil. Pregătirea diagnostică este separată, fără argument de selectare a modelului:120B, cazul2, turn3, o singură tentativă,14→15 rânduri în autoritatea originală,3→4 tentative de examen,7096 rezervă,0 retry/fallback.20B nu poate intra în bindingul acestei recepții. Variabilele vechi de autorizare nu activează planul.

`deployment/QUALITY_009_OBJECT_SINGLE_DIAGNOSTIC_PREPARATION.json` este o propunere sigilată, nu un grant: owner_inference_approved/live_enabled/ready_for_live_execution=false. Precizează lipsa ancorei actuale, aprobării după STOP, review-ului final Dot și a admiterii live separate; brokerul înghețat continuă să refuze turn3/Object. Nu există buton/comandă/workflow care să trimită acest plan. Structured Outputs rămâne implicit.

## Eșecul terminalului privat

CI47296332749/job144916684995 a citit receipt='' în testul detached tmux. Vechea sincronizare aștepta doar existența fișierului. Path.write_text deschide/creează fișierul înainte de scriere și închidere; existența nu semnalizează publicarea rezultatului. Reproducerea este acum deterministă în ACELAȘI test: copilul creează fișierul gol și așteaptă o barieră privată; părintele constată explicit fișierul gol (exact fereastra veche), eliberează bariera, apoi așteaptă promptul Saved emis după write_text. Păstrează assert accepted, sesiune detașată, prompt ascuns și absența URL-ului din întreg scrollback. Niciun timeout sau criteriu de acceptare nu a fost relaxat, nicio rerulare automată nu a fost adăugată.

CI verifică acum și tmux -V înaintea suitei generale, pentru ca lipsa terminalului să eșueze jobul în loc să ascundă această probă sub skip. Local, tmux lipsește; instalarea apt nu a fost posibilă din cauza permisiunilor/indexurilor indisponibile. Nu am ascuns această limită:57 teste relevante rulate,56 trecute/1 omis condiționat existent pentru tmux. Execuția reală obligatorie a terminalului și rezultatul8/8 trebuie confirmate din CI înainte de a declara remedierea integral validată.

## Protecții și predare

8 dovezi istorice byte-identice, bundle v2 b6dc149e neschimbat, grantul v2 consumat/dezactivat. Nicio cheie, inferență, cumpărare, serviciu public, modificare main/producție. Resursele raportate în profilul anterior nu sunt extrapolate pentru codul nou; nu s-au repetat benchmarkuri sau teste ale oracolelor. Alegerea condiționată Object diagnostic rămâne, fără declarație de fiabilitate superioară sau drept de finalizare a examenului cu un singur slot. Cerere finală Dot separată cu hashurile exacte ale surselor și testelor noi; verdictul său nu este presupus.

## Întărire finală: o singură imagine read-only

După primul checkpoint, verificarea concurenței a identificat necesitatea unei tranzacții explicite de citire. Istoricul, slotul și response_store sunt acum citite într-un singur snapshot SQLite; nu se combină stări dintre două commituri. O nouă probă WAL execută un DELETE concurent între citirea baseline și selectarea recepției: verificatorul vede coerent snapshotul anterior, iar o citire ulterioară refuză recepția eliminată.9 teste ale metadatelor și bindingului au trecut după această corecție, fără repetarea probelor funcționale neschimbate. Planul și hashurile cererii finale Dot au fost regenerate; CI final trebuie să corespundă acestei surse.
