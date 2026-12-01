# Introducere privată separată, rezistentă la deconectarea telefonului

Înlocuiește intrarea interactivă veche cu două etape independente. Nu se reinstalează monitorul și nu se reiau verificările încheiate. Zero inferență, fără ping-uri sintetice, fără modificarea flagurilor producției sau pornirea serviciilor.

## Utilizare din Cloud Shell Frankfurt

1. Rulează prima comandă. În sesiunea privată, copiază Ping URL-ul verificării „FILIP GUARD — 120B principal” și lipește-l la promptul ascuns, apoi Enter. Nu îl pune în comanda shell sau în chat.
2. Așteaptă `ai-model-url-saved-awaiting-other-url`. Apasă Enter pentru a închide sesiunea. Primul URL este acum persistent numai pe Oracle; configurația monitorului încă nu este modificată.
3. Rulează a doua comandă și introdu analog Ping URL-ul „FILIP GUARD — disponibilitate AI”. Succesul este `ai-model-private-config-installed-not-live-validated`. Aceasta confirmă numai intrarea configurației, nu livrarea e-mailurilor.
4. Dacă schimbi aplicația și Cloud Shell se deconectează, revino și rulează aceeași comandă a etapei. Ea reatașează sesiunea tmux existentă, fără un al doilea proces de introducere. Dacă sesiunea Cloud Shell a expirat complet, reluarea etapei cu același URL este idempotentă pe Oracle. Nu există retry SSH automat.
5. Dacă rezultatul SSH este incert, aceeași etapă cu același URL verifică starea persistentă; o valoare diferită este refuzată. Nu se șterge draftul sau configurația pentru a forța reluarea.

Dacă tmux lipsește din Cloud Shell, lansatorul se oprește înainte să citească URL-ul sau să facă SSH; nu instalează pachete și nu revine la intrarea fragilă veche. Nu se declară verificată disponibilitatea tmux pe terminalul proprietarului înaintea executării.

## Comanda 1 — 120B principal

```bash
python3 -c 'import hashlib,pathlib,subprocess,sys,tempfile,urllib.request; b=urllib.request.urlopen("https://raw.githubusercontent.com/Ciobanu87/filip-guard/061e26b16c9055453ea80e775a28b7f85fb86798/deployment/ENTER_AI_ALERT_CHECK_SEPARATE.py",timeout=15).read(65537); assert hashlib.sha256(b).hexdigest()=="9b4850e79315f454fbc45fb44d57c2fa60620ad1106bc925b7ba21f0c567e7fe","Integritate neconfirmata"; p=pathlib.Path(tempfile.mkdtemp(prefix="fg-private-entry-"))/"entry.py"; p.write_bytes(b); p.chmod(0o600); raise SystemExit(subprocess.run([sys.executable,str(p),sys.argv[1]]).returncode)' primary_url
```

## Comanda 2 — disponibilitate AI

```bash
python3 -c 'import hashlib,pathlib,subprocess,sys,tempfile,urllib.request; b=urllib.request.urlopen("https://raw.githubusercontent.com/Ciobanu87/filip-guard/061e26b16c9055453ea80e775a28b7f85fb86798/deployment/ENTER_AI_ALERT_CHECK_SEPARATE.py",timeout=15).read(65537); assert hashlib.sha256(b).hexdigest()=="9b4850e79315f454fbc45fb44d57c2fa60620ad1106bc925b7ba21f0c567e7fe","Integritate neconfirmata"; p=pathlib.Path(tempfile.mkdtemp(prefix="fg-private-entry-"))/"entry.py"; p.write_bytes(b); p.chmod(0o600); raise SystemExit(subprocess.run([sys.executable,str(p),sys.argv[1]]).returncode)' availability_url
```

Cod fixat la commit `061e26b16c9055453ea80e775a28b7f85fb86798`, SHA256 client `9b4850e79315f454fbc45fb44d57c2fa60620ad1106bc925b7ba21f0c567e7fe`. Cheia existentă `~/ssh-key-2026-11-26.key.txt`, host `opc@92.5.89.125`; ED25519 rămâne pin-uit la amprenta deja verificată din Console History. Nu se modifică și nu se șterge known_hosts existent.

## Durabilitate și protecții

- tmux are socket și configurație dedicate, fără hook-urile/logarea configurației utilizatorului. Niciun URL nu apare în argv, variabile de mediu, fișiere Cloud Shell, istoricul comenzilor, ieșirea SSH retransmisă ori GitHub. Datele private tranzitează memoria procesului, terminalul fără echo și stdin SSH criptat.
- Fiecare URL validat se salvează root-only 0600 pe Oracle în `/etc/filip-guard/healthchecks.ai-entry.pending.json`, sub blocare exclusivă. Draftul este legat de SHA256-ul configurației originale.
- Primul URL nu activează nimic. După ambele URL-uri distincte, se revalidează profilul privat existent, cele patru servicii inactive și toate flagurile false; configurația veche are copie privată, iar actualizarea este atomică cu fsync fișier și director. Draftul privat rămâne ca dovadă de recuperare.
- Același URL poate fi reconfirmat după pierderea răspunsului; o valoare diferită nu suprascrie nici draftul, nici configurația instalată. Schimbarea configurației de bază sau concurența duc la oprire conservatoare.
- Sursele publice ale ajutorului sunt trimise în comandă SSH; URL-ul privat este trimis exclusiv pe stdin, fără TTY remote și fără interpreter shell pentru valoarea introdusă. Erorile sunt reduse la mesaje fixe, fără traceback/stdout/stderr brut de la SSH.
- Disponibilitatea planului gratuit și integrarea e-mail au fost confirmate deja în etapa anterioară; nu sunt reverificate prin API și nu se fac pings sau e-mailuri aici.

## Validare

12 teste locale reușite; testul tmux real a fost omis local deoarece binarul nu există în acest mediu. În CI au trecut toate cele 13 teste noi, inclusiv terminalul detașat real, promptul ascuns persistent și absența URL-ului sintetic din scrollback. Cazuri: întrerupere între valori, pierderea confirmării, replay idempotent, crash înaintea înlocuirii configurației, ordine inversă, URL duplicat/diferit, bază modificată, lock ocupat, symlink/permisiuni, producție activă, SSH pin-uit, reatașarea fără lansare nouă și oprirea sigură fără tmux. Toate valorile testelor sunt sintetice.

Dovada CI: [run 46655222911](https://github.com/Ciobanu87/filip-guard/actions/runs/46655222911), commit `061e26b16c9055453ea80e775a28b7f85fb86798`, completed/success, toate cele 7 joburi verzi, 1403 teste în jobul principal. Procedura nu a fost încă executată cu URL-urile private ale proprietarului; nu se declară configurația completată sau e-mailurile livrate.
