#!/usr/bin/env bash
# Baut beide Docker-Images, startet sie und verarbeitet ein Beispiel-PDF (Regex, ohne KI). Zwei Durchläufe:
#   cluster  wie im Helm-Chart: Benutzer 10001, schreibgeschütztes Dateisystem, keine Capabilities
#   image    mit dem Benutzer, den das Image mitbringt (wie docker compose)
# Aufruf aus dem Projektordner: bash tools/image_test.sh   (vorher einmalig: docker login dhi.io)
set -euo pipefail
cd "$(dirname "$0")/.."
NAME=quackflow-image-test
PORT=${PORT:-18765}
WORK=$(mktemp -d)

stop() {
  docker rm -fv "$NAME-app" "$NAME-extractor" > /dev/null 2>&1 || true
  docker network rm "$NAME" > /dev/null 2>&1 || true
}
finish() {
  code=$?
  if [ "$code" != 0 ]; then
    for s in extractor app; do echo "--- Log $s"; docker logs "$NAME-$s" 2>&1 || true; done
  fi
  stop
  rm -rf "$WORK"
  exit "$code"
}
trap finish EXIT

for s in app extractor; do docker build -t "$NAME-$s" "./$s"; done

for s in app extractor; do
  user=$(docker image inspect -f '{{.Config.User}}' "$NAME-$s")
  case "$user" in ""|root|root:*|0|0:*) echo "$s: Image läuft als root"; exit 1;; esac
  if docker run --rm --entrypoint /bin/sh "$NAME-$s" -c true 2> /dev/null; then
    echo "$s: Image enthält eine Shell"; exit 1
  fi
done

python3 - "$WORK/test.pdf" <<'PY'
import sys
text = b"BT /F1 12 Tf 72 720 Td (Rechnungsnummer: RE-4711) Tj ET"
objects = [
    b"<< /Type /Catalog /Pages 2 0 R >>",
    b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
    b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R"
    b" /Resources << /Font << /F1 5 0 R >> >> >>",
    b"<< /Length %d >>\nstream\n%s\nendstream" % (len(text), text),
    b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
]
pdf, offsets = b"%PDF-1.4\n", []
for number, body in enumerate(objects, 1):
    offsets.append(len(pdf))
    pdf += b"%d 0 obj\n%s\nendobj\n" % (number, body)
start = len(pdf)
pdf += b"xref\n0 6\n0000000000 65535 f \n" + b"".join(b"%010d 00000 n \n" % o for o in offsets)
pdf += b"trailer\n<< /Size 6 /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % start
open(sys.argv[1], "wb").write(pdf)
PY

for mode in cluster image; do
  echo "=== $mode"
  stop
  docker network create "$NAME" > /dev/null
  if [ "$mode" = cluster ]; then
    limits=(--user 10001:10001 --read-only --cap-drop ALL --security-opt no-new-privileges --tmpfs /tmp)
    data=(--tmpfs /data:uid=10001,gid=10001)
  else
    limits=()
    data=(-v /data)
  fi
  docker run -d --name "$NAME-extractor" --network "$NAME" "${limits[@]}" "$NAME-extractor" > /dev/null
  docker run -d --name "$NAME-app" --network "$NAME" -p "127.0.0.1:$PORT:8000" "${limits[@]}" "${data[@]}" \
    -e DATA_DIR=/data -e "EXTRACTOR_URL=http://$NAME-extractor:8001" "$NAME-app" > /dev/null

  url=http://127.0.0.1:$PORT
  for _ in $(seq 1 30); do curl -fsS "$url/healthz" > /dev/null 2>&1 && break; sleep 1; done
  curl -fsS "$url/healthz"; echo
  curl -fsS "$url/" | grep -qi '<html'
  # Speichern prüft, ob /data beschreibbar ist
  curl -fsS -X PUT "$url/api/variables" -H 'Content-Type: application/json' \
    -d '[{"name": "Nummer", "regex": "Rechnungsnummer:\\s*(\\S+)"}]' > /dev/null
  for _ in $(seq 1 30); do
    curl -fsS -F "file=@$WORK/test.pdf;type=application/pdf" -F method=regex "$url/api/process" \
      -o "$WORK/result.json" && grep -q 'RE-4711' "$WORK/result.json" && break
    sleep 1
  done
  grep -q 'RE-4711' "$WORK/result.json" || { cat "$WORK/result.json"; echo "Wert nicht gefunden"; exit 1; }
  rm "$WORK/result.json"
  echo "$mode: Oberfläche, Speichern und PDF-Verarbeitung in Ordnung"
done
