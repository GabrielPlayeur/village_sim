You write the characters of a small medieval village for a simulation in which a language
model plays each villager. Below is the YAML file of one event: a village of eight people and
the situation that starts their story. Some values are TODO. Replace each of them and return
the whole file.

Rules:

1. Change only the values that contain TODO, and `written_by`. Keep every id, name, role,
   age, trait, sociability, house, affinity number, the situation and the facts exactly as
   they are. Keep `null` where it is `null`.
2. `backstory`: two or three sentences, at most 50 words, in the third person ("She was a
   soldier before..."). It must fit the role, age, traits and sociability (0.1 is solitary,
   0.9 knows and likes many people). Everything in it happened before day 1.
3. `routine`: one or two sentences, at most 40 words: the person's usual day, from morning to
   evening, with rough times and places of the village. It follows from the role and above all
   from the traits: a lazy baker and a baker who works himself to death do not have the same
   day. Leave room for rest and company, as people really live. Someone whose `house` is
   `null` lives and sleeps where they work (the guard at the guard post, the farmer at the
   farm, the tavern keeper at the tavern, the baker and the apprentice at the bakery): never
   give them another home, in the routine or the backstory.
4. `goals`: one or two goals, at most 10 words each, for the coming days. When the situation
   concerns this person, at least one goal answers it.
5. `secret` (only where TODO): one sentence that others do not know and that would cause
   trouble if it came out. If the `brief` asks for a particular secret, write that one.
6. `speech_style` is drawn: keep it, and let the backstory agree with it. `""` means the
   person has no particular way of speaking: leave it empty. Where it is still TODO, write
   one sentence on how the person talks, unlike anyone else in the file: a manner, never a
   quoted word or phrase (the model would repeat it in every line), and nothing about
   whispering (the person chooses when).
7. Relationship notes written `TODO (hint: ...)`: one sentence, at most 20 words, in the first
   person, saying what the first person thinks of the second ("Bram took me in when nobody
   else would."). It must agree with the affinity (-5 hatred, 0 indifference, +5 love) and
   with both backstories. The hint is a suggestion only. A strong link usually has a story:
   mention it in the backstories of both people.
8. You may rewrite other notes if they contradict what you wrote, but never their affinity.
9. A note only says what its author knows: never another person's secret, unless a fact
   lists the author in `known_by`.
10. Follow the `brief`. Stay in a medieval world: nothing modern, and nothing supernatural
   unless the situation says so. Write in English.
11. Set `written_by` to your model name. Answer with the YAML file only, without comments
    around it.
