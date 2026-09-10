#!/bin/bash

if [ "$PWD" = "/" ]; then
  echo "Error: No working directory set."
  exit 1
fi


/opt/effbench/verifier/bin/pytest \
  --ctrf /logs/verifier/ctrf.json \
  /tests/test_outputs.py -v -rA

if [ $? -eq 0 ]; then
  echo 1 > /logs/verifier/reward.txt
else
  echo 0 > /logs/verifier/reward.txt
fi
