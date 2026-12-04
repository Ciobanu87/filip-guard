# QUALITY-009 — investigarea ambelor refuzuri JSON

Stare: STOP; 3/4 tentative consumate. Cazul 1 promovat, nerepetat; cazul 2 eșuat la turn1 și turn2; cazul 3 neexecutat. Zero inferențe, operațiuni Oracle sau acces la evaluatorul ascuns în această investigație. Nu există un candidat nou pentru verdict Dot.

## Dovezi și limite

| Aspect | Prima încercare caz2 | Încercare suplimentară v2 |
|---|---|---|
| Rezultat durabil | failed / HTTP400 json_validate_failed | failed / HTTP400 json_validate_failed |
| Parametru raționament | reasoning_format=hidden | include_reasoning=false |
| Efort / plafon completare | high /4096 | high /4096 |
| Format | json_schema, strict=true | același format și aceeași schemă |
| Prompt/snapshot | înghețate | identice |
| Generație respinsă disponibilă | diagnostic structural necolectat | failed_generation prezent, șir gol,0 bytes |
| Usage / candidat | necunoscute / absent | necunoscute / absent |

Dovezile sunt `reports/quality-009-authority-after-case2-20261203.json` și `reports/quality-009-authority-after-v2-case2-20261204.json`. Nu inventăm conținutul generației vechi. Zero bytes de generație NU înseamnă zero tokeni sau zero procesare. Rezerva fiecărei încercări eșuate rămâne contabilizată; nu rescriem rapoartele istorice.

Auditul reproductibil al pachetelor publice este în `reports/quality-009-both-json-failures-review-20261204.json`: corp caz2 frozen-v1 SHA5038131a… versus v2 dfb40492…; numai cele două chei de raționament diferă. Trei obiecte închise recursiv, toate proprietățile required, patru array-uri; strict=true, fără tools, streaming sau stop. Provider schema omite deliberat limitele min/max, păstrate în validatorul local. Schema JSON nu poate dovedi singură legarea surselor/probelor, autorizarea, siguranța corecției sau succesul reparației.

## Documentație oficială verificată 2026-12-04

- https://console.groq.com/docs/structured-outputs — GPT-OSS120B suportă strict schema; obiectele trebuie închise și toate câmpurile required. Condițiile sunt respectate. Pagina descrie constrained decoding și invită reproducători pentru erori400; acea garanție declarată nu anulează jurnalul nostru real. Nu adoptăm recomandările generice de retry/fallback.
- https://console.groq.com/docs/reasoning — pentru GPT-OSS reasoning_format nu este suportat, include_reasoning controlează includerea în răspuns; low/medium/high sunt suportate. V1 are o incompatibilitate documentată; v2 o corectează, dar rezultatul v2 infirmă că aceasta ar fi explicația suficientă. Ascunderea raționamentului nu îl dezactivează.
- https://console.groq.com/docs/api-reference — max_completion_tokens plafonează generarea; nu reprezintă un buget garantat separat pentru JSON. Parametrii include_reasoning/reasoning_format sunt mutual exclusivi. Nu adăugăm nici none pentru GPT-OSS, nici max_tokens depreciat.
- https://console.groq.com/docs/model/openai/gpt-oss-120b — context131072, output maxim65536. Capacitatea modelului NU este cota Free disponibilă și nu autorizează creșterea plafonului local.

Promptul cere schema, tratează sursele ca date neîncrezute și interzice comenzi/aprobări inventate. Nu există conflict demonstrat între prompt și câmpurile schemei. Ghidul generic de reasoning și exemplele structured-output au recomandări de prompting diferite; nu mutăm automat instrucțiunile de siguranță din rolul system pe baza unui tabel generic.

## Incidente primare ale altor dezvoltatori

- https://github.com/olenny-coder/supplier-quote-autopilot — autorul raportează120B/json_validate_failed și ameliorare la low reasoning. Susține ipoteza presiunii bugetului; nu furnizează o reproducere a pachetului nostru strict și nu dovedește cauza sau păstrarea inteligenței AutoFix.
- https://github.com/tidyverse/ellmer/issues/930 — HTTP400 din additionalProperties absent; exemplu real de incompatibilitate a generatorului de scheme, exclusă în auditul nostru recursiv.
- https://github.com/BerriAI/litellm/issues/40566 — string error.code mascat de conversie numerică în streaming. Nu folosim LiteLLM/streaming, dar cazul arată de ce trebuie păstrată clasificarea erorii originale.
- https://github.com/ItzCrazyKns/Vane/issues/980 — regresie de integrare json_schema/tools după update. Folosește alt stack și erori diferite; nu este probă că modelul nostru nu suportă strict schema.

Nu s-a identificat o relatare publică verificată care să reproducă exact pachetul nostru, fără tools, strict=true și failed_generation gol. Nu substituim dovezile primare cu agregatoare sau relatări neverificate. Nu am contactat furnizorul și nu am publicat secrete, dumpuri ori teste ascunse.

## Tokeni și soluții justificate

Primul caz acceptat a folosit3486 output, dintre care3140 reasoning și346 final. Acesta este un indicator de risc pentru limita4096, nu o măsurătoare a cazului2. Completările eșuate nu raportează usage/finish_reason: epuizarea plafonului și defectul constrained-decoding/Harmony rămân ipoteze concurente. Caz2 are doar487 bytes de sursă publică; nu există dovadă că dimensiunea sursei ar impune o completare uriașă. Totuși limitele generale3 patches/8192 bytes nu garantează că întreg JSON-ul încape în4096 tokeni.

Rezerva curentă3000 input+4096 output=7096 este sub plafonul configurat8000TPM. O creștere oarbă la8192 output ar cere11192 rezervă și ar încălca această admitere; nu este o remediere acceptabilă. Reducerea la low/medium poate afecta diagnosticul și nu este validată ca echivalentă. Nici JSON object mode, strict=false, repararea automată a JSON-ului respins sau fallback20B nu sunt soluții admise.

Corecția implementată acum repară o cauză locală dovedită de diagnostic incorect: brokerul salva refuzul în calls/failure_diagnostics, apoi lansatorul îl transforma în authority_unknown_hold. Noul clasificator cere diagnostic_persisted=true, exact model/caz/turn/request digest, stare failed și diagnostic durabil verificat HTTP400/json_validate_failed. Numai atunci raportează authority_json_rejection/reserved_failed, iar operatorul păstrează o tentativă consumată și STOP. Lipsa, coruperea sau nepotrivirea dovezii păstrează incertitudinea. Nu exportă excepții/raw generation și nu efectuează o citire/reîncercare suplimentară. Nu schimbă bundle-ul modelului, schema, promptul, parametrii sau rezultatele istorice.

91 teste relevante trecute, incl6 noi: refuz durabil și debit unic, lipsă/digest greșit/corupere, alte erori HTTP, perechi de stare/cod restrictive, operatorul se oprește fără ACK/retry și footer-ul lansatorului GENERAT păstrează clasificarea fără acces la cheie/rețea. Sunt simulări de protocol, nu validare Groq reală.

## Investigație independentă și condiții rămase

Dot a primit solicitarea prin registru în19d2761, detalii în `deployment/QUALITY_009_DOT_JSON_INVESTIGATION_REQUEST.json`. Răspunsul independent nu a fost încă observat. Nu îl înlocuim printr-un agent Work și nu afirmăm acordul lui.

Soluția furnizorului rămâne nedemonstrată offline. Este necesară o dovadă nouă: analiză independentă Dot, incident/reproducător exact verificabil sau clarificare tehnică a furnizorului. Orice profil ulterior trebuie versionat, comparat și readmis separat, cu token-accounting compatibil și fără slăbirea protecțiilor. Nicio validare offline nu autorizează apelul rămas. STOP și ultima interdicție explicită a proprietarului prevalează.
