# How far a robot policy gets without fine-tuning

*I spent six weeks in a robot-policy competition changing everything except the weights. It got us from 0.23 to 0.55, and then it stopped.*

Originally published at <https://adithya.de/blog/how-far-a-robot-policy-gets-without-fine-tuning/>. Licensed under the Apache License 2.0, like the rest of this repository.


Six weeks. One robot policy. A submission a day, and one number back each time.

Most of what I learned had nothing to do with that number.

**TL;DR**

- Pick the model trained in the eval's own world. It gets you surprisingly far with no training.
- In a robot eval, thinking time is wall-clock time.
- One run is a rumour. The same container swung from 0.47 to 0.55.
- Our most convincing fix came from the gripper logs. Fourteen runs later, I can't show it won a single extra episode.

## The setup

The [Nebius × Positronic competition](https://competition.phail.ai) scores a Docker image that drives a simulated Franka arm. There are two simulators, MolmoSpaces and RoboLab, with 105 episodes each. The score is the mean of the two.

The catch: a quarter of a GPU, no network, 12 episodes at once, and the clock keeps running while the model thinks.

*Left: MolmoSpaces (MuJoCo): “pick up the shaker”. Right: RoboLab (Isaac Lab): “put the Rubik’s cube to the left of the bowl”, done in 11.6 s.* ([video](https://adithya.de/assets/blog/phail-null-space/molmospaces.mp4), [video 2](https://adithya.de/assets/blog/phail-null-space/robolab.mp4))

Every episode is a pass or a fail. Here's one from the organisers' highlight reel: same task, the public pi0.5 baseline and us.

*“Put the bowl in the grey bin”. Left: pi0.5, failed. Right: Null Space, completed. Clips from Positronic Robotics’ competition reel.* ([video](https://adithya.de/assets/blog/phail-null-space/reel-pi05.mp4), [video 2](https://adithya.de/assets/blog/phail-null-space/reel-nullspace.mp4))

## Pick the model that lives in the simulator

Day one, the organisers' GR00T example: **0.225**.

Day two, AllenAI's [MolmoBot-DROID](https://allenai.org/papers/molmobot), trained on 1.8M trajectories from *the same simulator*. No training, just a wrapper: **0.431**, almost double.

The wrapper had one trap. MolmoBot only reads the left shoulder camera, and the competition shuffles the two shoulder cameras every episode. A tiny left/right classifier fixed it, right 99.8% of the time. Hard-coding one camera would have shown the model a mirrored world in a third of the episodes.

## Thinking time is wall-clock time

I tried two textbook upgrades:

| Change | Score |
|---|---|
| baseline | **0.431** |
| 2× denoising steps | 0.322 |
| replan 2× as often | 0.203 |

Both made the robot slower, and the episode clock doesn't wait. Pick-and-place fell from 63 successes to 12.

So I went the other way: fewer steps, and the next chunk requested early so the arm never stops. Stage one ended at **0.650**.

## …which was overfitting

Then the organisers ran the leading containers somewhere else. Ours scored **0.248** in RoboLab and finished **1 of 30** episodes on a real Franka, with 5 safety stops.

It wasn't just us. The leading teams together finished 7 of 270 on the real arm. My speed tricks only worked because of how one simulator charges for time.

The untuned FLUX 3 Action went 6 of 10 on the same robot.

## Two models, one quarter of a GPU

Stage two added RoboLab, so I built a router. MolmoBot takes the simulator pick tasks it knows. Black Forest Labs' [FLUX 3 Action](https://bfl.ai) takes everything else. An FP8 build squeezed FLUX from 35 GB to 19.5.

A one-step distilled FLUX cut each call from 1.19 s to 0.34 s, and RoboLab jumped 0.067. When the organisers stopped saying which simulator was running, the router learned to decide from the instruction text alone.

## The noise floor

The chart I wish I'd made on day one:

*Chart: Same model, same settings, same 50 tasks. Anywhere from 20 to 30 succeed.* (interactive on [the blog post](https://adithya.de/blog/how-far-a-robot-policy-gets-without-fine-tuning/))

That swing moves the Total by ±0.025, which is more than most of my ideas were worth.

So I started writing down a prediction *before* every run, plus a rule for what happens after.

| Idea | Predicted (of 160) | Got | |
|---|---|---|---|
| two denoising steps | 72–86 | 70.3 | miss |
| smooth chunk seams, run 1 | 76–92 | 85.3 | hit |
| same container, run 2 | 76–92 | 75.0 | miss |
| gripper snap | 76–94 | 79.2, 87.8 | hit |
| snap, wider band | 76–92 | 84.1 | hit |

Run 1 of the smoothing was our best number yet. Run 2 wasn't. Without the rule I'd have shipped it.

*Chart: All 25 stage-two runs. The spread within an idea is as wide as the spread between ideas.* (interactive on [the blog post](https://adithya.de/blog/how-far-a-robot-policy-gets-without-fine-tuning/))

## The arm that stepped backwards

FLUX plans 1.9 s of motion at a time. At every new chunk the arm jumped five times further than usual, and backwards: a median cosine of −0.45 against its last motion.

*Chart: Smooth inside a chunk. A big jump at every boundary.* (interactive on [the blog post](https://adithya.de/blog/how-far-a-robot-policy-gets-without-fine-tuning/))

I smoothed the seam. Physically that's better. Score: 80.2 against 80.4 without it. The jump is real; it just wasn't what limited us.

## The gripper that let go

The biggest lab failure was "picked it up, never put it down". So I read the gripper logs.

FLUX's grip command sags. In 325 moments where a held object was lost, the command had slid from about 0.82 to 0.60. Fingers closed on an object sit between 0.65 and 0.89, so asking for less opens them, and the object falls.

*Chart: Left: what FLUX asks for. Right: what we send after snapping. Objects fall in the middle.* (interactive on [the blog post](https://adithya.de/blog/how-far-a-robot-policy-gets-without-fine-tuning/))

The fix was three lines: snap to fully closed at 0.5 or above, and only reopen at 0.3 or below (0.15 in the final version).

*Chart: RoboLab before and after the snap. The first six snapped runs all beat the old mean. It didn't last.* (interactive on [the blog post](https://adithya.de/blog/how-far-a-robot-policy-gets-without-fine-tuning/))

In the first six runs it looked like +0.03 on RoboLab, and one of them was our best board run, 0.547. I wrote it down as the one gain that held up.

Then I kept running it. After fourteen runs RoboLab averages 0.561. The same image without the snap: 0.557. The sag is real and the fix does what it says. It just didn't win more episodes.

## The ceiling

After the snap, the failures kept the same shape: missed grasps, dropped objects, drawers, flips, stacking. A wrapper can't fix that. It's skill.

So I tried to add skill: a careful second fine-tune of MolmoBot, with training data only, a low learning rate, and a private 320-episode test as the gate. $4 on one H100.

It made the model worse. The base got 195 of 320. The three checkpoints got 180, 188 and 180, and picking went down every time.

A model trained on 1.8M trajectories didn't learn from a few thousand more of the same.

**Why not fine-tune FLUX?** It's 35 GB, which meant more GPU than I had, and it was our best real-robot model. Training it on sim data would have been the stage-one mistake again. I never tested it.

**Why not pi0.5 or GR00T?** Honestly, there's no good technical reason. They fit, and they have training code. They started far behind, but the real reason was time. Every day I picked the experiment I could submit tomorrow over the one that might matter.

## Then a real arm

Sim is sim. So I spent our last credits putting the final image, snap and all, on Positronic's real Franka: eighteen tasks, twenty-one tries.

What surprised me was that it felt like the simulator. Same container, a short YAML listing the tasks and the tries per task, one `positronic eval run`. Someone in their lab sets up each scene from a written spec, the arm runs it, and a report comes back per task, including how far each miss got: reaching, in contact, moving it, at the target. The recordings download with one more command. You pay per episode plus per minute, so a 15-second success costs less than a 90-second flail.

I'd been running private sim checks the same way all of stage two. Going from sim to a real arm was a different task list, not a different setup.

*Real Franka, real time: “put the banana on the plate on the left”, 17 s.* ([video](https://adithya.de/assets/blog/phail-null-space/real-robot.mp4))

14 of 21. It did the everyday pick-and-place: sponge, spoon and cube into a bowl, banana and fork onto a plate, towel over a bowl, lid on the pan, pen out of a mug. It opened a drawer, closed one and slid a cup to the left. It missed the fiddly ones: turning a spoon, closing a box with its lid, a block into a cup, a cup into a drawer, a bottle it never reached, and two markers, one pushed around for the full 90 s. The successes took about 15 seconds. No safety stops.

Twenty-one episodes isn't a score. But the stage-one container got 1 of 30 on this arm, and this one didn't break.

## The recipe

Everything above, as one image:

- **Two models in 24 GB.** MolmoBot-DROID with 3 flow steps, and FLUX 3 Action DROID in its one-step FP8 package (`sd-fp8r`), with FLUX's text encoder moved to the CPU.
- **One regex picks the model, once per episode.** “Pick up the X”, with or without “and place it…”, goes to MolmoBot, and so does “open/close the X.” as the simulator writes it. Everything else goes to FLUX.
- **A queue per model,** so a fast call never waits behind a slow one.
- **Ask early.** Request the next chunk 4 steps (0.27 s) before this one runs out, then drop the first 4 actions of the answer, because the arm has already moved past them.
- **A left/right classifier** in front of MolmoBot, for the shuffled cameras.
- **The gripper snap** behind FLUX: close at 0.5, reopen at 0.15.

One script builds it from the public weights. The [README](README.md) has the steps, the reason for each part, and the score to expect.

## What I'm keeping

- **Latency is part of the policy.** A slower, smarter model is a different robot.
- **Read the actuators, not just the score.** The grip trace explained what the success rates couldn't.
- **Chunks have seams.** Blending is policy, not plumbing.
- **Know your noise first.** Predict, then run it twice. Then run it again. My best single run was luck.
- **Wrappers have a ceiling.** The right pretrained model gets you far. The rest takes training.

Next time I'd build a local eval bench in week one, put the policy on a real arm in week two instead of week six, measure the noise before the first idea, and spend the compute on data early.

*The robot evaluations in this work ran on the Positronic Robotics platform (<https://positronic.ro/>).*
