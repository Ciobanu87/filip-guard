# Reluare AutoFix — dovezi și lucrări deschise, 2 decembrie 2026

Proiectul **nu este finalizat**. Continuare de la `4bb4834517f92bd6cf6f114aabaae824a5839bd7`, exclusiv `filip-guard-development`. Misiunea, planul, checkpointurile și cele două studii tehnice recente au fost citite. Concursul rămâne închis; 120B principal și 20B exclusiv rezervă rămân neschimbate. Zero apeluri AI noi.

## Cod salvat și verificat

- `e8efbf7357ea5543a624d3fb7667df8d91898c9f`: pregătirea cazului de formular WordPress cu nonce servit din cache.
- `5523066a2fad2017379fe1902a33d5443706b82f`: blocarea succesului când hook-urile schimbă metadatele articolului; limite explicite pentru citirea metadatelor și teste negative.
- `674cf7bcd3babfd7708b6378571003fe93cc560a`: cazurile permalink/SMTP, încărcarea corecturilor în procese PHP proaspete și verificarea semnalului de incident AutoFix.

[CI 46829681793](https://github.com/Ciobanu87/filip-guard/actions/runs/46829681793) este completed/success, toate **7/7 joburi**. Job principal: **1420 teste**, 104,673 s. WordPress 7.1.5 / PHP 8.3 / MySQL 8.0.36: **47 teste**, 112,192 s. Joburile de browser, execuție izolată, infrastructură, operațiuni host și persistență au trecut. Nicio calificare Oracle nu a fost reluată.

Local: 51 verificări de contract relevante și nouă cazuri WordPress selectate, toate reușite; pentru cele din urmă s-au folosit PHP 8.4.28 / MariaDB 11.8.9, pe loopback. Acesta este un mediu suplimentar de laborator, nu dovadă de capacitate Oracle.

## Trei scenarii suplimentare, fără dublă contabilizare

| ID | Defecțiune și corectură demonstrată | Verificare și limită |
|---|---|---|
| WP-003 | Filtru de plugin care pune o regulă 404 înaintea regulilor WordPress; corectura păstrează regulile persistate. | Articol și pagină existente accesibile, rută inexistentă încă 404; digestul opțiunii de rewrite neschimbat; rollback condiționat al sursei. Nu este suport universal pentru rescrieri nginx/Apache. |
| WP-007 | Formularul primește nonce-ul editorului dintr-un fragment cache; corectura generează un nonce adecvat cererii curente când cel cache-uit nu poate fi validat. | Trimitere sintetică validă acceptată; nonce lipsă, fals sau din cache respins; mesaj gol respins; candidatul care elimină verificarea este refuzat în preflight. Nu este validarea unui plugin comercial de formulare. |
| WP-015 | Port SMTP greșit în configurația pluginului; corectura folosește portul receptorului sintetic. | PHPMailer/wp_mail și receptor SMTP real pe 127.0.0.1, destinatar exclusiv example.invalid și verificare independentă a mesajului primit. Portul greșit rămâne rezervat fără listener. Zero e-mailuri către un furnizor extern. |

Fiecare caz reproduce defectul în două instalări WordPress distincte cu aceeași versiune; folosește aprobare explicită de laborator, backup criptat al sursei și readback verificat, aplicare condiționată, verificare independentă, rollback forțat și rezultat persistent fără replay. Stocarea externă a acestor copii folosește simulatorul existent, nu B2. Nu se pretinde restaurarea unei baze de date comerciale sau livrare în inbox.

Totalul devine **56/100 reparații distincte demonstrate; 44 neexecutate**. Corecturile sunt redactate de maintainer, fără inferență nouă; nu reprezintă reparații autonome ale unor defecțiuni necunoscute modelului. Niciun profil de producție nu a fost relaxat.

## Efecte secundare ale hook-urilor

Companionul verifica deja câmpurile articolului după hook-uri, dar putea emite recipisă de succes la schimbarea exclusivă a metadatelor. Regresia pe harness-ul PHP controlat eșuează împotriva sursei anterioare `e8efbf7`; după corecție trece. Nu prezentăm acel baseline ca execuție WordPress reală.

Pe WordPress/MySQL real, o schimbare neaprobată de metadate și un hook cu exact trei invocări recursive produc `outcome_unknown`. Nu se încearcă restaurarea automată a metadatelor din backupul care conține doar conținut. Revocarea succesului păstrează hold-ul persistent al resursei; același plan nu generează o nouă cerere HTTP, iar un alt workspace cu revizie proaspătă nu poate continua. Se emite semnalul existent `autofix/failed`; aceasta nu dovedește livrarea lui prin e-mail.

Citirea directă ocolește cache-ul obiectelor: maximum 256 rânduri, 255 bytes/cheie, 4096 bytes/valoare, maximum 1.000.000 bytes total. SQL limitează rezultatul înainte să îl copieze în PHP. Erorile de citire și depășirile demonstrate blochează înainte de SQL-ul care modifică articolul. Metadatele nu sunt incluse în recipisă, raport sau eveniment. Această verificare privește exclusiv metadatele articolului țintă; nu acoperă termeni, alte obiecte, notificări sau efecte externe ale pluginurilor și nu certifică absența unui compromis al întregului site.

Studiile FG-ST-20261201-02.md și FG-ST-20261202-05.md au fost aplicate punctual: rezultat incert persistent, fără replay, metadate și recursie limitată. Nu au fost repetate testele istorice doar pentru a le înscrie în raport.

## Eșecuri păstrate

Runurile 46827592001 și 46828265168 nu sunt ascunse: preflight-ul pozitiv al nonce-ului a returnat HTTP 403 cu vechiul worker PHP de laborator. Validarea sursei se face acum în procese PHP proaspete la preflight și după aplicare/rollback; toate cazurile locale selectate și CI final au trecut. Nu se extrapolează aceasta la o procedură de invalidare a oricărui cache de producție. Nu s-au eliminat aserțiunile de siguranță pentru a obține rezultatul verde.

## Ce rămâne deschis

| Grup | Scenarii neexecutate |
|---|---|
| WordPress | WP-004, WP-005, WP-006, WP-008, WP-009, WP-010, WP-011 |
| WooCommerce | WOO-001–WOO-014 |
| Browser | WEB-010, service worker; laboratorul existent blochează explicit service workers |
| Date | DB-001, DB-003, DB-004, DB-005, DB-007, DB-008 |
| Operațiuni | OPS-002, OPS-003, OPS-004, OPS-006, OPS-007, OPS-008 |
| Alte platforme | PLATFORM-001–PLATFORM-010 |

Aceste scenarii nu au fost declarate reparate prin echivalarea cu o funcție sintetică diferită. Pentru unele lipsesc încă implementări/profile de laborator și verificări funcționale; altele cer acces autorizat la platformă ori intervenția furnizorului. O verificare care blochează corect o intervenție nu este contabilizată ca reparație. Lista exactă cu titlurile și clasa de execuție este în raportul JSON.

Rămân și următoarele condiții de finalizare:

1. Examenul autonom cu defecțiuni necunoscute și investigație proaspătă nu a fost executat. Instrucțiunea curentă interzice explicit apeluri AI reale suplimentare fără aprobare. Testele cu simulatoare sau corecturile maintainerului nu îl înlocuiesc.
2. Capacitatea întregii aplicații pentru 100 de clienți și admiterea globală a investigațiilor/reparațiilor sub limite de resurse nu sunt demonstrate. Dovada Oracle existentă pentru 100 de jurnale privește numai observerul; nu a fost repetată și nu este promovată la dovadă pentru aplicația completă.
3. Configurația privată a celor două canale Healthchecks pentru modele și livrarea noilor notificări nu sunt confirmate în dovezile curente. Confirmările anterioare DOWN/UP generale rămân valabile; nu se reconfigurează sau testează repetitiv acele canale. Valorile se introduc exclusiv prin ruta privată existentă, fără publicare în repository/chat.
4. Integrarea backupului SDK într-un worker izolat cu watchdog OS rămâne deschisă. Refuzul utilizării nesigure din thread nu a fost eliminat.
5. Compatibilitatea mai largă WordPress/WooCommerce, recuperarea datelor și platformele închise cer dovezi proprii. Nu au fost adăugate module, adaptoare live sau drepturi pentru a evita aceste condiții.

Nicio modificare pe main, în producție sau Oracle. Niciun cost, apel AI nou, e-mail extern, acces B2, comandă/plată/rezervare reală sau autoreparare a propriului cod AutoFix. Progresul de mai sus nu autorizează lansarea.
