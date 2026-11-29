#!/bin/sh
# Sends requests to the gateway; ERROR_PERCENT of them go to the "outage" alias (503).
set -u
counter=0
while true; do
  counter=$((counter + 1))
  model=healthy
  if [ $((counter % 100)) -lt "${ERROR_PERCENT:-2}" ]; then
    model=outage
  fi
  curl -s -o /dev/null http://gateway:8080/v1/chat/completions \
    -H 'Authorization: Bearer sk-slo-demo' \
    -d "{\"model\":\"${model}\",\"messages\":[{\"role\":\"user\",\"content\":\"ping\"}]}"
  sleep 0.1
done
