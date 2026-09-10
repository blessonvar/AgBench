#!/bin/bash

if [ "$PWD" = "/" ]; then
  echo "Error: No working directory set."
  exit 1
fi

# 缺失/损坏 cache 属于 Verifier infrastructure failure,不能沿用 stale reward 或记 task failure.
mkdir -p /logs/verifier
rm -f /logs/verifier/reward.txt
/opt/effbench/verifier/bin/python /tests/mnist_assets.py > /logs/verifier/assets.json || exit $?

/opt/effbench/verifier/bin/pytest \
  --ctrf /logs/verifier/ctrf.json \
  /tests/test_outputs.py -v -rA

if [ $? -eq 0 ]; then
  echo 1 > /logs/verifier/reward.txt
else
  echo 0 > /logs/verifier/reward.txt
fi
