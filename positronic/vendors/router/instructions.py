"""Patterns that tell a session's kind of task from its instruction, where its descriptor does not."""

# The instructions that MolmoSpaces' benchmark generator writes for its standard tasks start with the task's verb:
# "pick up the shaker.", "Pick up the shiny silver kettle", "pick up the fork and place it on the bowl.", "open the
# drawer.", "close the dresser.", "Pick up the <object> and place it in or on / next to the <object>". The case and the
# full stop vary between benchmark versions (the private pick-mini set writes "Pick up the ..." with no stop), so the
# pattern keys on the verb alone. It matches all 194 standard instructions of our competition runs and all 20 of
# pick-mini. The lab tasks of the v5 set (copies of the real lab, the same descriptor) carry hand-written
# instructions; of their 55 task names only one ("close the top drawer") starts with these verbs. MolmoBot fails the
# lab tasks (8/55) where FLUX does far better (25/55).
GENERATED_INSTRUCTION = r'(?i:pick up|open|close) the .+'
