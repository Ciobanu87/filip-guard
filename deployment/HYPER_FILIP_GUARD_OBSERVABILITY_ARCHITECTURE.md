# HYPER FILIP GUARD — modernizarea observabilității interne (2026-12-04)

## Decizie aprobată

Cele șapte consolidări aprobate de proprietar se integrează în motorul existent de diagnosticare și în planul Enterprise, fără modul comercial separat. QUALITY-009 rămâne prioritar. Sursa runtime validată 8f0da1e rămâne înghețată, main/producția neatinse, buget 0 lei, bilanț 4/4. Nicio instalare, inferență sau modificare de acces Oracle fără aprobarea distinctă necesară.

## Flux intern țintă

Evenimente structurate și metadate OpenTelemetry/Distributed Tracing autentificate și minimizate → corelare strictă tenant/incident/run → graf de dependențe și semnale statistice → Change Stream → motor determinist → Incident Packet compact → revizuire administrator și, numai cu autorizare separată, sinteză GPT-OSS. Referințele din memoria tehnică revizuită sunt recomandări, nu dovadă de cauză ori autorizație AutoFix. Orice reparare rămâne sub controalele existente.

| Consolidare | Implementare offline și limite |
|---|---|
| 1 Graf cauzal/topologic | Graf de relații de tip părinte-copil observate în trace și dependențe configurate; candidați de dependență, ciclu/conflict/lipsă părinte detectate. Relația nu demonstrează cauzalitate. |
| 2 Anomalii statistice | Mediană și MAD pe fereastră limitată, minim de încălzire, limite per tenant/componentă/metrică; fără învățare din valori anormale. |
| 3 Semnale precursoare | Bandă intermediară de deviație; semnal anticipativ, nu predicție garantată a unui incident. |
| 4 Storm Control | Coadă de priorități cu capacitate explicită, dedup în sesiune și semnal de blocare/conflict, concurență thread-safe. |
| 5 Incident Packet | Maximum 4096 bytes; numai enumuri, metadate allowlist, număr de dovezi, relații observate, categorii exception chain; fără log brut, identificatori de tenant/trace/incident, chei sau candidate. |
| 6 Motor determinist | Reutilizează incident_diagnostics_lab, dovezi și reguli locale, rezultat independent de AI; cauza fundamentală nu este inventată. |
| 7 Change Stream | Corelare temporală per tenant și dependență; modificările viitoare/alte tenanturi nu sunt incluse; istoricul trunchiat este marcat explicit. |

OpenTelemetry: implementată interfața internă de proiecție span/trace/parent cu câmpuri fixe; colectorul/SDK și exportul nu sunt instalați sau conectați. Exception Chaining: capturare categorii fără mesaje ori traceback. Memorie: referințe revizuite reutilizate offline, fără persistență nouă sau date private. Alertare: intenție internă deduplicată, nu livrare reală. Nu instalăm eBPF.

## Implementare și criterii de acceptare

Cod: lab/quality009/hyper_observability.py, test_hyper_observability.py, benchmark_hyper_observability.py, sursă 531a7790150f2d25d6448fb2079eb43419d86a7a. 22/22 teste noi offline. Raport reports/hyper-observability-synthetic-benchmark-20261204.json. Măsurătorile locale x86_64 pe sarcină sintetică 10/25/50/100 clienți acoperă corelarea și deduplicarea, nu reparații, site-uri active reale, Oracle ARM64 sau precizie reală. Pragul de capacitate Oracle rămâne nedemonstrat.

Înaintea oricărei activări reale: evaluare independentă Dot, integrare verificată a adaptorului autentic read-only pentru incidentul QUALITY-009, testare de regresie şi securitate pe sursa autorizată, integrarea controlată a colectării/alertelor, persistentă durabilă și recuperare în siguranță a cozii, teste de izolare şi resurse în configurația țintă, aprobare explicită. Nu adăuga permisiuni printr-un test offline. Nu utiliza GPT-OSS pentru loguri brute, autorizații, execuție sau stabilirea unilaterală a cauzei.
