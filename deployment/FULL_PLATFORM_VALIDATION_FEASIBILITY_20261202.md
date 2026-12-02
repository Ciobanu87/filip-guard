# Validarea integrală — resurse și blocaje verificate

Bază: 367d284. Nu s-au adăugat teste unitare, module de produs sau reparații declarate. Totalul rămâne 85/100; 15 deschise.

## Medii reale disponibile

| Platformă | Resursă fără licență comercială | Disponibilitate efectivă |
|---|---|---|
| WordPress | Distribuție oficială GPL și WP-CLI | Laborator CI existent: 7.1.5, PHP 8.3, MySQL 8.0.36; runtime absent local |
| WooCommerce | Plugin core public, versiune fixată și hash verificat în CI | Laborator CI existent: 11.3.1, fără gateway extern |
| PrestaShop | Sursă core publică și documentație oficială Docker | Nicio instalare actuală; sursa nu este o distribuție instalată/validată |
| Magento Open Source | Repozitoriu public și instalare contributor pentru laborator | Nicio instalare actuală; necesită PHP/Composer/SQL/OpenSearch compatibile și backendurile scenariului |

Inventar local: PHP, WP-CLI, MySQL/MariaDB, Docker, Podman, Composer, Redis și RabbitMQ nu sunt în PATH. Spațiu liber observat: 14,23 GiB. Memoria hostului raportată de /proc nu dovedește limita procesului/jobului. Nu s-a accesat Oracle și nu se declară alte runtime-uri instalate pe baza dovezilor istorice.

PrestaShop oferă sursa core fără adaosuri comerciale; pachetul installer poate include module comerciale opționale. Pentru laborator se preferă sursa core revizuită. Metadata release observată este 9.2.1, fără asseturi de distribuție în răspunsul consultat. Pentru Magento, endpointul latest a returnat 2.4.10-alpha1; nu se selectează automat un alpha. Orice laborator nou necesită versiune stabilă fixată, distribuție/dependențe verificate și limite de resurse, fără servicii publice. Existența surselor gratuite nu înseamnă că laboratorul este deja disponibil.

## Calea completă de acceptare

1. Reproducerea defectului precis pe platforma reală, pe date sintetice.
2. Plan revizuit și aprobare explicită a intervenției din laborator.
3. Backup criptat al tuturor resurselor afectate, readback verificat; recuperare fezabilă pentru datele nou sosite.
4. Test într-o instalare separată compatibilă, inclusiv regresii ale funcțiilor critice.
5. Aplicare condiționată pe starea aprobată și verificare independentă a comportamentului.
6. Rollback forțat verificat și recuperare după întrerupere, fără replay sau pierderea tranzacțiilor.

WP-008: lipsesc perechea concretă de pachete vulnerabil/corectat și dovada oficială a remedierii. Poarta existentă de hash respinge un pachet invalid, dar nu actualizează și nu recuperează atomic întregul plugin. Adaptorul de sursă modifică un singur fișier; nu îl promovăm la suport de update de pachet. Pachetele publice pot fi selectate pentru un caz reprezentativ fără cont de client, dar un plugin ales arbitrar fără defect dovedit nu închide WP-008.

WOO-005: lipsesc handlerul concret, contractul evenimentului/fulfillment și reconcilierea operațiunilor externe incerte. Constrângerea unică SQLite și idempotența stocului core nu demonstrează exact-once pentru debit/expediere. Un serviciu local poate proba numai contractul implementat de acel serviciu; nu reprezintă certificarea procesatorului real.

PrestaShop: cazurile module/template și migrare cer instalare reală, fișiere și schema precisă. Adaptorul JSON/SQLite nu poate fi folosit pentru a declara reparată o migrare MySQL. Magento: invalidarea cache-ului necesită taguri/indexeri reali, iar consumerul necesită broker și semantica ACK/retry; testele generice nu închid aceste cazuri.

Lipsa contului unui client nu este în sine un blocaj inevitabil pentru un laborator open source. Lipsesc acum mediul executabil, cazul fidel și pentru unele intervenții capabilitatea de aplicare/recuperare. Nu s-a instalat sau introdus un adaptor nou pentru a ocoli lista închisă de funcționalități. Nu este necesară o aprobare repetată pentru citiri/analize deja autorizate.

## Furnizori

OPS-008: observații DNS datate și incident/recuperare confirmată. PLATFORM-002: capabilități efective ale planului și extensiei Shopify. PLATFORM-009: dovezi de incident și revenire a platformei. PLATFORM-010: recipise sanitizate și reconciliere autorizată la procesator. Niciun cont, upgrade, debit, refund sau schimbare DNS nu este creat/efectuat în această etapă.

## Surse oficiale

- [WordPress](https://wordpress.org/about/license/)
- [WooCommerce](https://woocommerce.com/document/installing-uninstalling-woocommerce/)
- [PrestaShop source](https://www.prestashop-project.org/download/)
- [PrestaShop Docker](https://devdocs.prestashop-project.org/9/basics/installation/environments/docker/)
- [Magento source](https://github.com/magento/magento2)
- [Magento requirements](https://experienceleague.adobe.com/en/docs/commerce-operations/installation-guide/system-requirements)
- [Magento contributor install](https://developer.adobe.com/commerce/contributor/guides/install/)
