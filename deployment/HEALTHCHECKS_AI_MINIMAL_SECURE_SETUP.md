# Introducerea securizată a celor două canale AI existente

Nu se creează alte canale, conturi, chei SSH sau servicii. Monitorul host/incidents existent rămâne. Proba nativă a cititorului criptat este deja salvată și nu se repetă. Nicio inferență sau tranzacție reală.

Intervenția necesară: deschizi Cloud Shell Frankfurt, lipești o singură comandă, apoi copiezi cele două Ping URL-uri ale verificărilor existente „FILIP GUARD — 120B principal” și „FILIP GUARD — disponibilitate AI” în cele două câmpuri ascunse din terminal. Valorile nu se introduc în chat, capturi sau fișiere GitHub. Nu este necesară configurarea GitHub Secrets.

```bash
python3 - <<'PY'
import hashlib, subprocess, urllib.request
url = 'https://raw.githubusercontent.com/Ciobanu87/filip-guard/c347052a98dccf574d6b0d6b043c657274574282/deployment/ENTER_AI_ALERT_CHECKS_CLOUD_SHELL.sh'
with urllib.request.urlopen(url, timeout=30) as response:
    script = response.read(32769)
if len(script) > 32768 or hashlib.sha256(script).hexdigest() != '1d875c5e871cc7e5b4d0e1dc18a12933ffa4f727035bd210eca76d79aafce9c4':
    raise SystemExit('Reviewed entry script mismatch; no SSH attempted')
subprocess.run(['bash'], input=script, check=True)
PY
```

Fiecare valoare validă se salvează imediat criptat pe server, cu binding la configurația și proba nativă verificate. Dacă telefonul se deconectează după primul câmp, rulezi aceeași comandă: se solicită numai valoarea rămasă. Un canal deja introdus nu este suprascris. Valori identice între canale, o schimbare concurentă sau o probă necorespunzătoare opresc operațiunea. Dacă TTY-ul nu permite ascunderea inputului, intrarea este refuzată în loc să activeze un fallback cu echo.

Comanda verifică SHA-256 al scriptului public, iar scriptul verifică separat cele două surse publice imutabile. Folosește cheia și pinul SSH aprobate existente. Niciun URL secret nu intră în argumente, environment, stdout sau configurație JSON nouă în clar. Copia intermediară și copia finală sunt criptate de host; valorile decriptate rămân numai în memoria proceselor/pipe.

Rezultatul așteptat este `encrypted-ai-checks-installed-not-live-validated` sau `encrypted-ai-checks-already-installed-not-live-validated`, cu `real_ai_calls: 0` și `production_active: false`. Nu înseamnă încă e-mailuri livrate. Pentru etapa următoare sunt necesare dovada tranzițiilor sintetice DOWN/UP pe canalele AI și confirmarea primirii mesajelor; nu se fac apeluri AI pentru această verificare. Nu se curăță artificial o stare DOWN pentru a pretinde sănătatea modelului.

Validarea pregătită: 20 de teste ale intrării/operatorului, inclusiv deconectare după primul câmp, reluare fără repetare, valori duplicate și binding greșit. Launcherul, hashurile, pinul SSH și ambele ramuri ale promptului ascuns au fost executate offline cu date sintetice și SSH simulat. Nu este pretinsă introducerea ori livrarea reală a valorilor lipsă.
