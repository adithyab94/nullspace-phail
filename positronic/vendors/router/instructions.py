"""Patterns that tell a session's kind of task from its instruction, where its descriptor does not."""

# The instructions that MolmoSpaces' benchmark generator writes for its standard tasks: "pick up the shaker.", "pick up
# the fork and place it on the bowl.", "open the drawer.", "close the dresser." (bench-v1), and "Pick up the <object>
# and place it in or on / next to the <object>" (bench-v2). All 194 such instructions seen in our runs match; none of
# 61 hand-written RoboLab instructions does. The lab tasks of the v5 set (copies of the real lab, the same descriptor)
# carry hand-written instructions, and MolmoBot fails them (8/55) where FLUX does far better (25/55).
GENERATED_INSTRUCTION = (
    r'(?:pick up|open|close) the [^.]+?(?: and place it on the [^.]+?)?\.'
    r'|Pick up the .+ and place it (?:in or on|next to) the .*[^.]'
)
