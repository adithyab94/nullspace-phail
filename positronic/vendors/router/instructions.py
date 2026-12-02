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

# The task types MolmoBot serves, from the instruction alone: the descriptor will be empty in both simulators, as it
# is on the real DROID robot (organizer update, 2 December), so it cannot choose the model. MolmoBot takes picks
# ("Pick up the shiny silver kettle", "pick up the shaker."), pick-and-place written with "place"
# ("pick up the fork and place it on the bowl.", "... and place it in or on / next to the ..."), and open/close written
# in the generator's lower case with a full stop ("close the dresser."). Everything else goes to FLUX. On our logs:
# 321 of 333 MolmoSpaces standard and pick-mini instructions match (the misses are open/close or RoboLab class
# names), no MolmoSpaces lab instruction (they write "put"), 3 of 110 RoboLab instructions ("Pick up the orange
# measuring cup", "Pick up the green vegetable block", "Pick up the banana and place it in the bowl"), and none of
# the 10 real-robot tasks of the 10 November check ("Put the marker in the bag", "Move the toy to the left", ...).
MOLMOBOT_TASK = r'(?i:pick up the (?:(?!\band\b).)+|pick up the .+ and place it .+)|(?:open|close) the .+\.'
