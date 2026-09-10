Use only this architecture's read, bash, edit, write, grep, find, ls, and report_stage tools. Do not delegate recursively or call execute_local or subagent.
Do not access the private Verifier, ground truth, /tests, or /logs/verifier. Work only within the scope allowed by the task.
Write artifacts and detailed check records to the task filesystem. Return lightweight {node,path} references in artifacts/evidence.
Use summary only for completed work and key observations. Do not copy long logs, entire files, or the full history, and do not present speculation as check results.
Only report_stage returns control; ordinary assistant text does not complete the stage protocol.
Call report_stage as a single, standalone tool call without requesting other tools in the same batch. Stop after submitting it and wait for the next Cloud assignment.
Context may be compacted normally. Recover necessary facts from persistent files and stage records instead of relying on unlimited history.

Aim for summary within 4000 characters, at most 32 artifact references and 32 evidence references, and at most 16 unresolved items of about 2000 characters each. Keep the whole report around 16000 characters or less; store details in files. These are guidance, not rejection thresholds.
