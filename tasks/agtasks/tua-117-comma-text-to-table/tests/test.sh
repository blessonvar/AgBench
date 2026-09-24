#!/bin/bash
# Copyright (c) Meta Platforms, Inc. and affiliates.
# All rights reserved.
#
# This source code is licensed under the license found in the
# LICENSE file in the root directory of this source tree.


      set -euo pipefail

# Private-cache failures are infrastructure errors; exit before the old score=0 fallback.
rm -f /logs/verifier/reward.txt
python3 /tests/verifier_assets.py --check

      persist_artifacts() {
        mkdir -p /logs/artifacts || true
if [ -f /app/Graphemes_Sound_Letter_Patterns.docx ]; then
  cp /app/Graphemes_Sound_Letter_Patterns.docx /logs/artifacts/$(basename /app/Graphemes_Sound_Letter_Patterns.docx) || true
fi
      }

      trap persist_artifacts EXIT

      mkdir -p /logs/verifier || true

      if score=$(/opt/venv/bin/python /tests/test_outputs.py); then
        :
      else
        score="0"
      fi

      printf '%s\n' "$score" > /logs/verifier/reward.txt
