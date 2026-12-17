# How far a robot policy gets without fine-tuning

*I spent six weeks in a robot-policy competition changing almost everything except the model weights. This is what helped, what didn't, and why I stopped there.*

Originally published at <https://adithya.de/blog/how-far-a-robot-policy-gets-without-fine-tuning/>. Licensed under the Apache License 2.0, like the rest of this repository.

For six weeks this autumn I sent a robot policy to a competition, about once a day, and got one number back each time. The policy was a Docker image. The robot was a simulated Franka arm on the organisers' machines.

I used public models and worked on everything around them: which model to run, when to ask it for the next move, and what to do with its answer. Some of that helped a lot. Some of it looked like it helped until I ran it again.

**TL;DR**

- Switching to a model trained in the same simulator as the test nearly doubled my score on the second day.
- The episode clock runs while the model thinks, so a slower model can score lower even if its answers are better.
- The final image scored anywhere from 0.46 to 0.53 over ten identical runs. One run tells you very little.
- I found a real fault in how the gripper was being driven, and fixed it. After fourteen runs I can't show that it won a single extra episode.

## The setup

The [Nebius × Positronic competition](https://competition.phail.ai) runs your image against two simulators, MolmoSpaces and RoboLab, with 105 episodes in each. The score is the mean of the two.

You get a quarter of a GPU and no network, and you serve up to 12 episodes at once. The clock doesn't stop while the model is working.

| | |
|---|---|
| [![A simulated Franka arm picking up a salt shaker on a kitchen counter in MolmoSpaces.](media/molmospaces-poster.jpg)](https://adithya.de/assets/blog/phail-null-space/molmospaces.mp4) | [![A simulated Franka arm placing a Rubik's cube to the left of a red bowl in RoboLab.](media/robolab-poster.jpg)](https://adithya.de/assets/blog/phail-null-space/robolab.mp4) |

*Left: MolmoSpaces (MuJoCo): “pick up the shaker”. Right: RoboLab (Isaac Lab): “put the Rubik’s cube to the left of the bowl”, done in 11.6 s. Click a picture to play the clip.*

Here is the same task from the organisers' highlight reel, done by the public pi0.5 baseline and by our entry.

| | |
|---|---|
| [![pi0.5 fails to put a bowl in a grey bin in simulation.](media/reel-pi05.jpg)](https://adithya.de/assets/blog/phail-null-space/reel-pi05.mp4) | [![Null Space puts the red bowl in the grey bin in simulation.](media/reel-nullspace.jpg)](https://adithya.de/assets/blog/phail-null-space/reel-nullspace.mp4) |

*“Put the bowl in the grey bin”. Left: pi0.5, failed. Right: Null Space, completed. Clips from Positronic Robotics’ competition reel. Click a picture to play the clip.*

## Picking a model

On the first day I submitted the organisers' GR00T example, mostly to check that I could. It scored **0.225**.

On the second day I wrapped AllenAI's [MolmoBot-DROID](https://allenai.org/papers/molmobot), which was trained on 1.8M trajectories from the same simulator the competition was using. It scored **0.431** without any training from me.

The wrapper needed one extra piece. MolmoBot only looks through the left shoulder camera, and the competition shuffles the two shoulder cameras from episode to episode. From the right-hand camera everything looks mirrored, and a fixed choice would have been wrong in about a third of the episodes. So I trained a tiny left/right classifier, which is right 99.8% of the time.

## The clock keeps running

Next I tried two changes that should make a policy like this more accurate: more denoising steps, and replanning more often.

| Change | Score |
|---|---|
| baseline | **0.431** |
| 2× denoising steps | 0.322 |
| replan 2× as often | 0.203 |

Both meant more time spent computing, and the arm stood still while it waited. With the more frequent replanning, pick-and-place went from 63 successes to 12.

So I went the other way, with fewer steps, and asked for each new chunk of motion before the current one ran out, so that the arm never had to stop. That took stage one to **0.650**.

Then the organisers tried the leading teams' images in places we hadn't tuned for. Ours scored **0.248** in RoboLab. On a real Franka it finished **1 of 30** episodes and triggered 5 safety stops. The leading teams together managed 7 of 270 on the real arm, so I wasn't alone, but I had spent most of stage one tuning to the way one simulator charges for time.

FLUX 3 Action, straight from its authors, finished 6 of 10 on that same robot.

## Two models in a quarter of a GPU

Stage two added RoboLab to the score, so I ran two models behind a small router. MolmoBot gets the simulator's own pick tasks, which it was trained on. Black Forest Labs' [FLUX 3 Action](https://bfl.ai) gets everything else. FLUX needs 35 GB as released. An FP8 build brought it down to 19.5 GB, and moving its text encoder to the CPU made room for both.

Moving to a distilled FLUX that needs one step instead of four cut each call from 1.19 s to 0.34 s, and RoboLab went up by 0.067. Later the organisers stopped telling us which simulator was running, so the router now decides from the wording of the instruction.

## How noisy is one run?

I should have made this chart in the first week.

![Dot plot of MolmoBot&#x27;s successes on the same 50 tasks across 18 runs with identical settings: from 20 to 30, mean 25.3.](media/molmobot.svg)

*Same model, same settings, same 50 tasks. Anywhere from 20 to 30 succeed.*

Those ten tasks between the best and worst run move the Total by about ±0.025. Most of my ideas were worth less than that.

After seeing it, I started writing down a prediction before each run, along with what I would do if it came true. The numbers here are successes out of the 160 episodes that FLUX handles.

| Idea | Predicted | Got | |
|---|---|---|---|
| two denoising steps | 72–86 | 70.3 | miss |
| smooth chunk seams, run 1 | 76–92 | 85.3 | hit |
| same container, run 2 | 76–92 | 75.0 | miss |
| gripper snap | 76–94 | 79.2, 87.8 | hit |
| snap, wider band | 76–92 | 84.1 | hit |

The first run of the chunk smoothing was the best I had seen so far. My rule said to run it again before keeping it, and the second run was ten episodes worse. Without the rule I would have shipped it.

![Dot chart of the Total score of 39 board runs from 25 November to 11 December. The 19 runs before the gripper snap score 0.39 to 0.52; the 20 runs with it 0.45 to 0.55.](media/runs.svg)

*All 39 stage-two runs. The spread within an idea is as wide as the spread between ideas.*

## A jump at every chunk

FLUX plans 1.9 seconds of motion at a time. When I plotted its commands, the first step of each new plan was about five times larger than a normal step, and it usually pointed back the way the arm had come (median cosine −0.45 with the previous motion).

![Bar chart. Between steps inside a FLUX action chunk the commanded arm moves 0.024 radians (median). On the first step of each new chunk it jumps 0.126 radians (median), and more than 0.275 in one boundary in ten.](media/boundary.svg)

*Smooth inside a chunk. A big jump at every boundary.*

I blended each new plan into the old one, which smoothed out the jump. The average over two runs was 80.2 successes, against 80.4 without it. The jump is real, but it wasn't what was costing us episodes.

## Dropped objects

The most common failure in the lab scenes was picking something up and never putting it down, so I went through the gripper logs.

FLUX doesn't hold its grip command steady. I found 325 moments where the arm lost an object it was holding, and in those the command had drifted from about 0.82 down to 0.60. Fingers closed around an object sit somewhere between 0.65 and 0.89. Ask for less than that and they open.

![Two histograms. Before: of FLUX&#x27;s gripper commands on 55 lab episodes, 17% are below 0.1 (open), 32% above 0.9 (closed) and 51% sit in between. After snapping: 23% open, 77% closed, nothing in between.](media/grip.svg)

*Left: what FLUX asks for. Right: what we send after snapping. Objects fall in the middle.*

The fix is three lines of code that snap the command to open or closed. At 0.5 or above, close fully. Once closed, stay closed until the command drops to 0.3 (0.15 in the final version).

![Dot chart of RoboLab scores with the same one-step FLUX. Four runs without the gripper snap: 0.541 to 0.577, mean 0.557. Fourteen runs with it: 0.503 to 0.622, mean 0.561. The two groups overlap.](media/robolab.svg)

*The same FLUX without and with the snap. No real difference.*

In the first six runs it looked like +0.03 on RoboLab, and one of them was the best board run we ever had, 0.547. I wrote it up as the one improvement that had held.

I kept running it anyway. After fourteen runs the RoboLab average is 0.561. The same image without the fix averages 0.557. The command no longer sags, and the score hasn't moved.

## Trying to train

By then the failures had stopped changing from version to version: missed grasps, drawers, flipping things over, stacking. Code around the model wasn't going to fix those. The model had to get better at them, and that means training.

I had already tried once. In stage one I fine-tuned MolmoBot on demonstrations of opening and closing things, because opening was its weakest skill. I mixed in a little of its original picking data so that it wouldn't forget, and it was far too little. The score dropped from 0.61 to 0.51. Opening and closing didn't improve, and it got worse at picking things up.

The second try, in the last week, was more careful. I used MolmoBot's own pick data with a low learning rate, and tested each checkpoint on 320 private episodes before letting it near the board. It cost $4 on one H100. The original model got 195 of 320. The three checkpoints got 180, 188 and 180.

So the final entry has no weights of mine in it, apart from that camera classifier.

## Why I stopped there

The first reason is money. I had about $140 in Nebius credits for the whole competition, and I didn't want to add much of my own. An H100 costs about $3 an hour. One of them cost me $35 because the script that was meant to shut it down was waiting for itself, and the machine sat idle for eleven hours overnight.

Doing the training properly would have meant thousands of new demonstrations of the tasks we were failing, then two or three rounds of training. I put that at $500 to $1,500. I wasn't willing to pay that myself for a decent chance of getting nothing.

That isn't the whole story, though. A small LoRA on FLUX would have cost something like $20 to $45 by my own estimate, and I had enough credit left for it. I had ten days to go, and reasons to expect trouble: the adapter might not survive the move to the one-step model, and my image was already close to the size limit. I could have found out with less than $10 of GPU time. I didn't.

I think the first failed fine-tune put me off. It only showed that I had used the wrong data, and I treated it as a sign that fine-tuning was too risky. The $500 to $1,500 was also a guess that I never checked against a real run.

As for pi0.5 and GR00T, both would have fit and both have training code. They started a long way behind, and every day I chose the experiment I could submit tomorrow.

If you have a small budget for something like this, set the training money aside in the first week. Spend it on demonstrations of what your model fails at, and keep enough of the old data in the mix that it doesn't forget what it could already do.

## On a real arm

I spent the last of the Positronic credits on their real Franka, with the final image exactly as submitted: eighteen tasks, twenty-one episodes.

Running it was much like running the simulator. It's the same container, a short YAML file with the tasks and the number of tries, and one `positronic eval run`. Someone in their lab sets up each scene from a written spec and the arm runs it. The report shows how far every attempt got, from reaching, to touching the object, to having it at the target, and you can download the recordings. You pay per episode plus per minute, so a quick success costs less than a 90-second failure. I had been running private simulator checks the same way for weeks.

![A real Franka arm picking up a banana and putting it on a red plate on the left of a cluttered table.](media/real-robot.gif)

*Real Franka, real time: “put the banana on the plate on the left”, 17 s.*

It finished 14 of 21, with no safety stops. The everyday pick-and-place mostly worked: sponge, spoon and cube into a bowl, banana and fork onto a plate, a towel over a bowl, a lid onto a pan, a pen out of a mug. It opened one drawer, closed another and slid a cup to the left. Successes took about 15 seconds.

It failed at turning a spoon, closing a box with its lid, putting a block into a cup and putting a cup into a drawer. It never reached one bottle. It also missed two markers, and pushed one of them around the table for the full 90 seconds.

Twenty-one episodes is too few for a success rate. Still, my stage-one image finished 1 of 30 on this arm.

## What is in the final image

- **Two models in 24 GB.** MolmoBot-DROID with 3 flow steps, and FLUX 3 Action DROID in its one-step FP8 package (`sd-fp8r`), with FLUX's text encoder moved to the CPU.
- **One regex that picks the model, once per episode.** “Pick up the X”, with or without “and place it…”, goes to MolmoBot, and so does “open/close the X.” as the simulator writes it. Everything else goes to FLUX.
- **A separate queue for each model,** so a fast call never waits behind a slow one.
- **Early requests.** The next chunk is requested 4 steps (0.27 s) before the current one runs out. The first 4 actions of the answer are dropped, because the arm has already moved past them.
- **The left/right classifier** in front of MolmoBot, for the shuffled cameras.
- **The gripper fix** behind FLUX: close at 0.5, reopen at 0.15. I kept it, although I can't show that it helps.

## Reproduce it

One script builds the image from the public weights. You need Docker, about 120 GB of disk, and Hugging Face access to the FLUX weights, which are for non-commercial use only.

```bash
git clone https://github.com/adithyab94/nullspace-phail
cd nullspace-phail
nullspace/build_final.sh docker.io/<you>/<private-repo>:nullspace-v15
```

**Expect a Total of about 0.50, usually between 0.45 and 0.55.** Our final entry, submission `4f342bf4ca309735`, scored 0.533. That was the best of ten runs of the same image; the mean is 0.499.

Its image digest is `sha256:b68df452ff35fe3979e74d910beaa3a351dc7e0e1bcdaeeaa792658389b40660`. The image itself stays private because it contains the FLUX weights, so the repository lists checksums you can compare with your own build.

If you fine-tune a policy for these tasks, you can use this image as the untrained baseline. Run both several times and compare the averages, because a single 0.55 is within reach of luck.

The [front page of this repository](../README.md) has the reason for each part, the file checksums, and every stage-two run.

## What I'd do differently

- Measure the noise in the first week by running one image several times, before trying any idea.
- Get the policy onto a real arm in the second week. I waited until the sixth, long after the first real-robot result had shown that I was tuning for the wrong thing.
- Build a local test bench early, so that an idea doesn't cost a day's submission.
- Look at what the motors are being told to do. The gripper and chunk problems were both obvious in the logs and invisible in the score.
- Set aside the training budget at the start, and run a small test before deciding that it's too expensive.

*Code and write-up are under the [Apache License 2.0](../LICENSE). The model weights keep their own licences; FLUX 3 Action is for non-commercial use only.*

*Thank you to [Nebius](https://nebius.com) and [Positronic Robotics](https://positronic.ro/) for the credits, and for running the competition.*

*The robot evaluations in this work ran on the Positronic Robotics platform (<https://positronic.ro/>).*
