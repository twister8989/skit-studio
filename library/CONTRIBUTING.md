# Adding to the library

A part is an ordinary Skit scene with a few facts at the top, so you can open, change and share one like any other.

1. Build it in Skit, inside one group. Give the pieces plain names, such as "Mug handle": people change colors by name.
2. Save it: `library` with `action: "save"`, `object`, `name`, a one-line `about`, a few `tags` and `by`. Give its real height in metres as `tall`, or its longest side as `long`. For a movement, add `kind: "motion"`, `from_time` and `to_time`, with the whole character as `object`.
3. Run `./skit-mcp --check library/your-part.skit` from the repository root, replacing `your-part.skit` with the saved filename.
4. Look at it: `library` with `action: "show"`.

For a motion to fit other characters, name the joints Hips, Chest, Neck, Head, Arm L, Forearm L, Hand L, Thigh L, Shin L, Foot L, and the same with R.

Everything here is CC0: anyone can use it for anything. Only add what you made yourself, and no characters, logos or designs that belong to someone else.
