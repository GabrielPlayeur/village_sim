// The team table, shared by report.typ and team_task_allocation.typ.
// Replace the git accounts with full names and student numbers before submitting.
#let members = (
  (
    "gabriel",
    "Simulation engine and training pipeline",
    [Engine: ticks, actions, memory, conversations, nightly reflection, logs and resuming.
      Prompts, event files and edge cases. Dataset builder, LoRA training script, server scripts.
      Replay integration (run list, villager sheet, dialogue box). Documentation.],
  ),
  (
    "EstebanLaBanane",
    "Village generation and visual replay",
    [Random villagers, village builder and starting stories, YAML conversion, relationship rules.
      First Pygame visualizer: map, sprites, movement between houses.],
  ),
  (
    "Gerodi47",
    "Evaluation",
    [Two-pass interview judge, rubric and prompts, strict validation and recovery of answers,
      comparison with human scores, result tables and figures for 36 simulations.],
  ),
)
#let team-table = table(
  columns: (auto, 3.6cm, 1fr),
  table.header([*Member*], [*Responsibility*], [*Work delivered*]),
  ..members.map(m => (raw(m.at(0)), m.at(1), m.at(2))).flatten(),
)
