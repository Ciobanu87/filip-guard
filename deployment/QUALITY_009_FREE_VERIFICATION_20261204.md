# QUALITY-009 — verificare fără login și fără inferență, 4 decembrie 2026

Aprobarea de maximum patru tentative totale rămâne valabilă. Bilanțul cunoscut
rămâne două consumate: cazul 1 promovat, cazul 2 eșuat, cazul 3 neexecutat.
Nu am relansat autentificarea, citit cheia, accesat Oracle sau făcut cereri Groq.

## Ce putem stabili din cheia existentă și dovezile păstrate

| Dovadă / metodă | Ce stabilește | Ce nu stabilește |
| --- | --- | --- |
| GET /openai/v1/models deja efectuat cu cheia instalată, HTTP200 | Cheia a fost acceptată atunci; 120B și 20B figurau în catalog | Planul actual, facturarea, soldul zilnic sau permisiunea unei completări viitoare |
| Antetele celor două tentative reale | Limite și ferestre raportate la acele momente | Starea actuală a contului; limitele configurabile nu identifică unic un cont Free |
| Dovezile proprietarului din 3 decembrie | Free/no billing confirmate la observația consemnată | Absența unei modificări ulterioare pe care nu am observat-o |
| API Reference oficial, consultat acum | Endpointuri documentate pentru modele/inferență/fișiere/batch etc. | Nu am identificat un endpoint documentat de plan/facturare pentru cheia obișnuită |
| Prometheus Metrics oficial | Funcție de metrici disponibilă numai nivelului Enterprise | Nu este verificare de gratuitate pentru un cont Free; nu am probat endpointul |

Repetarea GET-ului de modele ar repeta o verificare finalizată fără să producă
proba de facturare lipsă. Nu trimit cheia către endpointuri ghicite, pagini de
console, servicii terțe sau suport. Nu testez un endpoint plătit ca metodă de
identificare a planului și nu folosesc o inferență pentru această verificare.

Referințe primare verificate:
- https://console.groq.com/docs/api-reference — răspunsul Models descrie modelele, nu planul contului.
- https://console.groq.com/docs/billing-faqs — upgrade-ul din Free necesită metodă de plată; facturarea/istoricul sunt gestionate în Console.
- https://console.groq.com/docs/rate-limits — limitele sunt ale organizației și există configurări particulare; nu sunt certificat de plan.
- https://console.groq.com/docs/prometheus-metrics — Enterprise only.
- https://console.groq.com/docs/projects — cheile aparțin proiectelor, iar politicile sunt moștenite din organizație.

## Alternativa minimă, fără o nouă autentificare în browserul cloud

Proprietarul poate reconfirma starea actuală a ACELEIAȘI organizații: Free,
fără metodă de plată și fără upgrade/modificări de facturare de la dovada
anterioară. Această reconfirmare se atribuie explicit proprietarului și se
coroborează cu dovezile existente; nu se numește verificare automată prin API.
Dacă proprietarul nu poate confirma, este necesară o confirmare actuală a
contului de la Groq ori dintr-o sesiune proprie deja autentificată. Nu am trimis
mesaje suport și nu cer cheia API. O întrebare numai despre starea contului a
fost prezentată proprietarului; răspunsul nu este presupus.

Până atunci free_plan_currently_verified=false și ready_for_live_execution=false.
Cotele exacte rămân separat necunoscute. Este păstrată politica explicită deja
aprobată pentru sold necunoscut: limite configurate suficiente, rezervare
conservatoare, max4 total, STOP prima eroare, zero retry/fallback. Acceptarea
soldului necunoscut NU ține loc de confirmare Free/no billing și NU acordă
alte apeluri. Nu pretind că limitele publice sunt soldul curent.

## CI și corecția preventivă a lansatorului

CI 47208261632 pentru 4947f3e este final success, opt din opt joburi, 1.623 teste
generale trecute. Nu l-am rerulat. În analiza căii native am găsit două omisiuni:
lansatorul nu avea alternativa de scop v2 în poarta dinaintea descriptorului de
cheie, iar operatorul v2 nu includea manifest_sha256 în dovada emisă.

Regresia pe funcția main a lansatorului GENERAT a eșuat înainte de corecție.
Corecția adaugă numai scopul/sigiliul v2 exacte, 120B, sloturile caz2/turn2 și
caz3/turn1, plafon4, aprobările și Free/no-billing/custodie/cote obligatorii.
Operatorul leagă manifestul existent. Os.open este blocat în test; nu se citește
nicio cheie. Și politica de sold necunoscut este transmisă integral, fără a
transforma remaining_quotas_confirmed=false în true.

84 verificări locale relevante au trecut după corecție, incluzând controale
negative de gratuitate/cote, non-replay, plafon, incertitudine și ACK. Sunt teste
sintetice de mecanism, nu inferențe sau reparații. Corecția nouă necesită propriul
CI final înainte de execuție; CI-ul sursei precedente nu este substituit.

## Coordonarea Dot

Registrul curent nu conține un răspuns nou de custodie v2. Cererea existentă
`deployment/QUALITY_009_DOT_V2_CUSTODY_REQUEST.json` a fost completată cu locul
răspunsului și angajamentul actual al runtime-ului. Dot trebuie să confirme numai
disponibilitatea/separarea și acceptarea amendamentului public. Nu cer repetarea
cazului1, a testelor funcționale sau a repetițiilor deja finalizate. Nu citesc
oracolele/testele ascunse și nu autentific un verdict doar din registrul public.
Confirmarea pe canalul privat original și verdictul exact al noului candidat2
rămân condiții pentru cazul3. Aprobarea proprietarului pentru continuare nu se
solicită din nou. Nu declar coordonarea închisă înainte de răspunsul Dot.


## Rezultat CI final al corecției

Sursa `68fe574f2c16ed0409a4f0a9f14a559d075ae128`, CI
https://github.com/Ciobanu87/filip-guard/actions/runs/47283199018 : toate cele
opt joburi completed/success, 1.627 teste generale trecute, inclusiv integrarea
WordPress/WooCommerce. Nu a fost rerulat workflow-ul sursei precedente.
Acest follow-up modifică numai documentația/raportarea, nu runtime-ul testat.
Gratuitatea actuală și răspunsul privat Dot rămân neconfirmate; nicio inferență
sau probă API nouă nu a fost făcută. Aprobarea max4 și bilanțul real2/4 se păstrează.
