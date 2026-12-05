# Guide serveur : du clone au modèle évalué

Commandes à copier-coller, étape par étape. Remplacer `<user>` et `<ip-du-serveur>` une seule fois,
à l'étape 1 ; toutes les autres commandes se collent telles quelles.

Serveur : une NVIDIA L20 (46 Go), 47 Go de RAM, pas de swap, Ubuntu 22.04, en Chine. Modèle
professeur : Qwen3.6-35B-A3B en FP8, servi par vLLM, thinking désactivé.

Depuis le serveur, GitHub et Hugging Face sont coupés ou instables. Le code arrive donc par SSH
depuis ta machine (étape 3), et les paquets, Python et les modèles passent par des miroirs
chinois (étape 2).

---

## Étape 0 : sur ta machine, publier le code

```bash
cd ~/village_sim
git push origin master
git push origin --delete esteban    # optionnel : la branche est fusionnée
git branch -d events                # optionnel : branche locale intégrée
git branch -D npc-generation        # optionnel : contenu intégré, mais git la voit non fusionnée
```

## Étape 1 : sur ta machine, un raccourci SSH

```bash
cat >> ~/.ssh/config <<'EOF'
Host village
    HostName <ip-du-serveur>
    User <user>
    ServerAliveInterval 60
EOF
ssh village
```

## Étape 2 : sur le serveur, vérifications et outils

```bash
nvidia-smi                  # L20, ~46 Go libres
df -h ~                     # au moins 60 Go libres
sudo apt-get update && sudo apt-get install -y git tmux rsync
# les mises à jour automatiques ne doivent pas changer le pilote pendant un run : sinon NVML
# répond "NVML/RM version mismatch" et vLLM ne trouve plus le GPU jusqu'au redémarrage
sudo apt-mark hold $(dpkg -l | awk '/^ii/ && $2 ~ /nvidia/ {print $2}')
curl -LsSf https://astral.sh/uv/install.sh | sh
source ~/.local/bin/env

# miroirs : paquets Python (Tsinghua), Python lui-même (npmmirror), modèles (hf-mirror)
cat >> ~/.bashrc <<'EOF'
export UV_DEFAULT_INDEX=https://pypi.tuna.tsinghua.edu.cn/simple
export UV_PYTHON_INSTALL_MIRROR=https://registry.npmmirror.com/-/binary/python-build-standalone
export HF_ENDPOINT=https://hf-mirror.com
EOF
source ~/.bashrc
```

## Étape 3 : envoyer le code par SSH, puis installer le projet

Sur le serveur, un dépôt vide qui accepte les push et met ses fichiers à jour à chaque push :

```bash
git init ~/village_sim
git -C ~/village_sim config receive.denyCurrentBranch updateInstead
```

Sur ta machine, une fois (ensuite, `git push village master` suffit à chaque mise à jour) :

```bash
cd ~/village_sim
git remote add village village:village_sim
git push village master
```

Sur le serveur :

```bash
cd ~/village_sim
git log --oneline | head -3    # les derniers commits de ta machine
uv venv --python 3.12 .venv
source .venv/bin/activate
uv pip install -e ".[dev]"
pytest -q                   # attendu : tous les tests passent
```

Si le téléchargement de Python échoue malgré le miroir : `sudo add-apt-repository ppa:deadsnakes/ppa`,
`sudo apt-get install -y python3.12-venv`, puis relancer `uv venv --python 3.12 .venv`.

## Étape 4 : sur le serveur, environnement vLLM séparé

vLLM installe PyTorch et CUDA : il vaut mieux ne pas le mélanger avec le projet.

```bash
uv venv --python 3.12 ~/vllm-env
source ~/vllm-env/bin/activate
# --only-binary : une version compilée, jamais une compilation locale sans CUDA (sans vllm._C)
uv pip install -U "vllm>=0.17" --only-binary vllm
python -c "import torch; print(torch.__version__, torch.version.cuda, torch.cuda.is_available())"
# attendu : ... True
vllm --version
```

## Étape 5 : sur le serveur, télécharger le modèle (environ 37 Go)

Dans tmux, pour que le téléchargement survive à une déconnexion.

```bash
tmux new -s download
source ~/vllm-env/bin/activate
echo $HF_ENDPOINT              # doit afficher https://hf-mirror.com
hf download Qwen/Qwen3.6-35B-A3B-FP8
# si "hf" est introuvable : huggingface-cli download Qwen/Qwen3.6-35B-A3B-FP8
```

Si le téléchargement est coupé, relancer la même commande : il reprend où il s'était arrêté.
Les élèves de l'étape 13 viennent du même miroir.

Pour te détacher et laisser tourner : `Ctrl-b` puis `d`. Pour revenir : `tmux attach -t download`.

## Étape 6 : sur le serveur, lancer le serveur du modèle

```bash
tmux new -s vllm
source ~/vllm-env/bin/activate
cd ~/village_sim
bash scripts/serve_teacher.sh
```

Attendre la ligne `Application startup complete` (quelques minutes), puis se détacher avec
`Ctrl-b` puis `d`. Vérifier qu'il répond :

```bash
curl -s localhost:8000/v1/models | head -c 300
```

## Étape 7 : sur le serveur, vérifier le premier appel

```bash
cd ~/village_sim && source .venv/bin/activate
export VILLAGE_BASE_URL=http://localhost:8000/v1
export VILLAGE_MODEL=qwen3.6-35b-a3b
EXTRA='{"top_p": 0.8, "top_k": 20, "chat_template_kwargs": {"enable_thinking": false}}'
python scripts/check_model.py --extra-body "$EXTRA"
```

Le script doit finir par `All checks passed.` Il affiche les tokens en entrée, en cache et en
sortie, et le nom exact du modèle. Il échoue si une réponse contient un bloc de raisonnement, n'est
pas du JSON valide, est trop longue, ou si le serveur ne rapporte pas l'usage des tokens.

S'il signale du **JSON invalide**, retirer le parseur de raisonnement puis relancer le serveur :

```bash
sed -i '/--reasoning-parser qwen3/d' scripts/serve_teacher.sh
tmux attach -t vllm         # Ctrl-c, puis relancer : bash scripts/serve_teacher.sh
```

## Étape 8 : sur le serveur, premières parties pilotes

```bash
cd ~/village_sim && source .venv/bin/activate
export VILLAGE_BASE_URL=http://localhost:8000/v1 VILLAGE_MODEL=qwen3.6-35b-a3b
EXTRA='{"top_p": 0.8, "top_k": 20, "chat_template_kwargs": {"enable_thinking": false}}'

# 1. Smoke : 2 jours, environ 300 appels
python -m village.run --event config/events/smoke.yaml --backend openai --pilot --extra-body "$EXTRA"
python scripts/timeline.py runs/pilot/*_smoke_* | less

# 2. Rumor : 5 jours, environ 700 appels, dans tmux
tmux new -s run
python -m village.run --event config/events/rumor.yaml --backend openai --pilot --extra-body "$EXTRA"
# Ctrl-b puis d pour te détacher

# 3. Interviews de fin de partie
python -m village.interview runs/pilot/*_rumor_*
less runs/pilot/*_rumor_*/interviews/default/report.md
```

- Le résumé affiché en fin de run doit indiquer `0 WITH THINKING` et une part en cache élevée.
- Si une partie est interrompue : `python -m village.run --resume runs/pilot/<dossier>`.

## Étape 9 : sur ta machine, d'autres événements (optionnel)

Pas besoin du serveur. Douze événements sont déjà écrits dans `config/events/` : dix pour le
dataset et deux de test (`missing_coin_101` et `102`, jamais dans le dataset). Pour en ajouter
(les seeds 1 à 10 et 101-102 sont déjà pris) :

```bash
cd ~/village_sim && source .venv/bin/activate
python scripts/build_village.py --seed 11 --count 20
python scripts/backstory_prompt.py config/events/drafts/<brouillon>.yaml > prompt.txt
# donner prompt.txt à l'IA, coller sa réponse dans le brouillon (sans les lignes ```yaml et ```)
python scripts/build_village.py --check config/events/drafts/<brouillon>.yaml
git mv config/events/drafts/<brouillon>.yaml config/events/
python scripts/event_diversity.py config/events/*.yaml
git add config/events && git commit -m "Written events" && git push
```

`git push village master` les envoie sur le serveur. Il faut ensuite
les ajouter à la liste `EVENTS` de l'étape 11. Détails : [backstories.md](backstories.md).

## Étape 10 : sur ta machine, rapatrier les runs et interroger à distance

```bash
cd ~/village_sim
rsync -avz --partial village:village_sim/runs/ runs/
python scripts/timeline.py runs/pilot/<dossier> --npc mara

# Le modèle du serveur sur ta machine, pour les interviews (laisser ce terminal ouvert)
ssh -N -L 8000:localhost:8000 village
# dans un autre terminal :
python -m village.interview runs/pilot/<dossier> --questions config/interviews/default.yaml
```

Un run de 5 jours fait environ 15 à 30 Mo et se compresse à peu près dix fois
(`tar czf runs.tgz runs/`). `runs/` n'est pas versionné : le garder sur un disque partagé.

## Tout d'un coup : les étapes 11 à 15 sans surveillance

Une fois les étapes 2 à 4 faites (les étapes 5 à 7 sont dans le script) :

```bash
tmux new -s weekend
cd ~/village_sim && source .venv/bin/activate
bash scripts/weekend.sh 2>&1 | tee -a runs/weekend.log
# Ctrl-b puis d pour te détacher ; tmux attach -t weekend pour revenir
```

`runs/weekend.status` liste les phases et les échecs, avec l'heure. Après une coupure ou un
redémarrage, relancer la même commande : le script saute ce qui est déjà fait et reprend les runs
interrompus. Les étapes ci-dessous détaillent ce qu'il fait, pour les lancer une à une.

## Étape 11 : sur le serveur, les runs du professeur (le dataset brut)

Il faut d'abord avoir réussi les étapes 7 et 8 avec le professeur du serveur. Les réglages ont été
mis au point sur DeepSeek (OpenRouter), et Qwen n'a encore joué aucune partie : lire la timeline du
pilote avant de lancer des dizaines de runs.

Chaque événement est joué avec plusieurs seeds : même village, autre histoire. 10 événements × 3
seeds font 30 runs d'environ 700 appels, donc à peu près 20 000 appels. Quatre runs tournent en
même temps, parce qu'un run seul n'envoie que 8 requêtes à la fois et que vLLM en sert 64.

```bash
tmux new -s data
cd ~/village_sim && source .venv/bin/activate
export VILLAGE_BASE_URL=http://localhost:8000/v1 VILLAGE_MODEL=qwen3.6-35b-a3b
export EXTRA='{"top_p": 0.8, "top_k": 20, "chat_template_kwargs": {"enable_thinking": false}}'
EVENTS="conflict_5 dragon_6 election_8 festival_2 party_3 potion_9 quiet_7 rumor_1 spy_10 treasure_4"
mkdir -p runs/logs
for S in 1 2 3; do for E in $EVENTS; do echo "$E $S"; done; done | xargs -P 4 -L 1 bash -c \
  'python -m village.run --event config/events/$0.yaml --seed $1 --backend openai --quiet \
   --extra-body "$EXTRA" > runs/logs/$0_$1.log 2>&1 && echo "ok $0 $1" || echo "ECHEC $0 $1"'
```

- Un run fini a un `summary.json` : `ls runs/2026*/summary.json | wc -l` compte les runs finis.
- Un run en échec se reprend sans repayer ses appels :
  `python -m village.run --resume runs/<dossier> --extra-body "$EXTRA"`. Sa raison est à la fin de
  `runs/logs/<event>_<seed>.log`.
- Pour en avoir plus, relancer la boucle avec `for S in 4 5 6`.
- Ne pas mettre `missing_coin_101/102` dans `EVENTS` : ce sont les événements de test, joués à
  l'étape 14 (et `build_dataset.py` les refuse de toute façon).

## Étape 12 : sur le serveur, construire le dataset

```bash
cd ~/village_sim && source .venv/bin/activate
python scripts/build_dataset.py runs/2026* --out data/v1
cat data/v1/stats.json
```

- Le résultat est `data/v1/train.jsonl` et `val.jsonl`, dans le style de prompt `short`, celui
  que les élèves verront. La validation prend des événements entiers, que l'élève n'a jamais vus.
- `stats.json` donne le nombre d'exemples par tâche et ce qui a été jeté, et pourquoi. Si une
  raison de rejet dépasse quelques pour cent, lire des exemples avant d'entraîner.
- Pour lire quelques exemples : `shuf -n 3 data/v1/train.jsonl | jq .`
- `--tasks decide speak reflect summarize` laisse `narrate` de côté si on garde un grand modèle
  pour narrer.

## Étape 13 : sur le serveur, entraîner les élèves (LoRA)

Le GPU ne peut pas servir le professeur et entraîner en même temps : arrêter vLLM d'abord
(`tmux attach -t vllm`, puis `Ctrl-c`).

```bash
cd ~/village_sim && source .venv/bin/activate
uv pip install -e ".[train]"
uv pip install flash-linear-attention   # noyaux Triton des couches linear attention de Qwen3.5
export USE_HUB_KERNELS=0     # transformers irait chercher ses noyaux sur huggingface.co, injoignable

# Vérification en 3 pas sur le plus petit élève : le modèle se charge, le template est
# compatible avec nos prompts, la loss baisse
python scripts/train_student.py --model Qwen/Qwen3.5-0.8B --data data/v1 --out models/dry \
    --max-steps 3 --limit 16
```

Ensuite, les quatre tailles à la suite, dans tmux :

```bash
tmux new -s train
cd ~/village_sim && source .venv/bin/activate
for M in Qwen3.5-0.8B Qwen3.5-2B Qwen3.5-4B Qwen3.5-9B; do
  python scripts/train_student.py --model Qwen/$M --data data/v1 --out models/$M-v1 --merge \
    > models/$M-v1.log 2>&1
done
```

Par défaut, un exemple à la fois et 16 pas d'accumulation (batch effectif de 16) : les logits
d'un long exemple sur les 248 000 tokens du vocabulaire de Qwen3.5 prennent environ 4 Go, et un
batch de 4 ne tient pas dans la L20, même pour le 0,8B.

- Chaque dossier `models/<élève>-v1/` contient l'adaptateur LoRA, `merged/` (le modèle complet,
  servi à l'étape 14), `loss.json` (courbes d'entraînement et de validation) et `lengths.json`.
- Une erreur `the template changes the prompt` vient du template de chat de l'élève, pas des
  données : changer d'élève, ou adapter `encode()` dans `train_student.py`.
- En cas de manque de mémoire malgré tout : `--max-length 3072` (les exemples plus longs, surtout
  des `reflect`, sont alors écartés).

## Étape 14 : sur le serveur, faire jouer les modèles sur les événements de test

Chaque modèle joue les deux événements de test avec les mêmes seeds. Le professeur sert de
référence, les modèles de base (non entraînés) montrent ce que le fine-tuning apporte. Le même
script sert n'importe quel modèle : `MODEL` donne le chemin, `NAME` le nom vu par l'API.

```bash
# terminal 1 (tmux new -s vllm) : servir un modèle, ici un élève entraîné
cd ~/village_sim && source ~/vllm-env/bin/activate
MODEL=models/Qwen3.5-2B-v1/merged NAME=student bash scripts/serve_teacher.sh
```

```bash
# terminal 2 (tmux new -s eval) : jouer les tests avec ce modèle
cd ~/village_sim && source .venv/bin/activate
export VILLAGE_BASE_URL=http://localhost:8000/v1 VILLAGE_MODEL=student
export EXTRA='{"top_p": 0.8, "top_k": 20, "chat_template_kwargs": {"enable_thinking": false}}'
for E in missing_coin_101 missing_coin_102; do for S in 1 2; do
  python -m village.run --event config/events/$E.yaml --seed $S --backend openai --quiet \
    --prompt-style short --extra-body "$EXTRA" --runs-dir runs/eval/Qwen3.5-2B-v1
done; done
```

Recommencer pour chaque modèle (`Ctrl-c` dans le terminal 1, puis relancer avec un autre `MODEL`),
en changeant `--runs-dir` :

| Modèle | `MODEL=` | `--prompt-style` | `--runs-dir` |
|---|---|---|---|
| professeur | `Qwen/Qwen3.6-35B-A3B-FP8` | `full` | `runs/eval/teacher` |
| élève entraîné | `models/Qwen3.5-<taille>-v1/merged` | `short` | `runs/eval/Qwen3.5-<taille>-v1` |
| élève de base | `Qwen/Qwen3.5-<taille>` | `short` | `runs/eval/Qwen3.5-<taille>-base` |

Les runs de `runs/eval/` ne vont jamais dans le dataset : ne pas les passer à `build_dataset.py`.

## Étape 15 : évaluer

```bash
cd ~/village_sim && source .venv/bin/activate
# les interviews : chaque run est interrogé par le modèle qui l'a joué (le serveur de ce
# modèle doit tourner)
for R in runs/eval/Qwen3.5-2B-v1/*/; do python -m village.interview $R; done

# les chiffres de comportement, une colonne par run
python scripts/behaviour_report.py runs/eval/teacher/*_missing_coin_101_* \
    runs/eval/Qwen3.5-2B-v1/*_missing_coin_101_* runs/eval/Qwen3.5-2B-base/*_missing_coin_101_*
# l'écart entre les histoires de plusieurs runs du même événement
python scripts/compare_runs.py runs/eval/*/*_missing_coin_101_*
# les réponses d'un même PNJ dans deux runs
python scripts/compare_interviews.py runs/eval/teacher/*_missing_coin_101_* runs/eval/Qwen3.5-2B-v1/*_missing_coin_101_*
```

- `summary.json` de chaque run donne les sorties valides, les actions illégales et les replis
  (fallbacks).
- `interviews/default/report.md` met les réponses de début et de fin côte à côte.

**Pas encore dans le code**, à faire avant le rapport :

- un juge LLM qui note les réponses aux interviews, et une cinquantaine de réponses notées à la
  main pour le vérifier ;
- la mesure des performances (appels/s, tokens/s, VRAM de chaque modèle en Q4) ;
- les graphiques qualité / taille / débit ;
- le visualiseur de replays.

---

## À ne pas oublier

- Garder les fenêtres tmux `vllm`, `run`, `data` et `train` ouvertes. `tmux ls` liste les sessions en cours.
- Les parties pilotes (`runs/pilot/`) et d'évaluation (`runs/eval/`) n'entrent jamais dans le dataset ;
  `scripts/rerender.py` les refuse de toute façon.
- Noter la sortie de `check_model.py` et le résumé du pilote `rumor` : ils servent à ajuster les
  prompts et les limites de tokens (512 et 1 200) d'après de vrais chiffres.

---

## Surveiller le script du week-end (sur le serveur)

```bash
cd ~/village_sim
cat runs/weekend.status                       # les phases passées, avec l'heure, et chaque échec
grep FAILED runs/weekend.status               # seulement les échecs
tail -20 runs/weekend.log                     # les dernières lignes du script
tmux attach -t weekend                        # la fenêtre du script (Ctrl-b puis d pour ressortir)
```

Avancement des runs :

```bash
grep -l '"status": "finished"' runs/2026*/summary.json | wc -l        # runs du professeur finis (sur 30)
ls -d runs/2026*/ | wc -l                                             # runs commencés
for d in runs/eval/*/; do echo "$d $(grep -l '"status": "finished"' $d*/summary.json 2>/dev/null | wc -l)/4"; done
ls runs/eval/*/*/interviews/default/summary.json 2>/dev/null | wc -l  # interviews finies
```

Ce qui tourne en ce moment :

```bash
nvidia-smi                                    # mémoire du GPU : vLLM (~42 Go) ou entraînement
R=$(ls -td runs/2026*/ runs/eval/*/*/ 2>/dev/null | head -1)
tail -1 $R/events.jsonl | jq -c '{tick, type}'                        # dernier tick du run le plus récent
tail -f $R/events.jsonl | jq -r 'select(.type=="utterance") | "\(.tick) \(.actors[0]) → \(.actors[1]): \(.payload.text)"'
```

Pendant l'entraînement :

```bash
ls models/                                    # un dossier par élève commencé ; merged/ = fini
tail -c 400 models/Qwen3.5-2B-v1.log          # barre de progression : pas faits / total, temps restant
grep -o "'loss': [0-9.]*" models/Qwen3.5-2B-v1.log | tail -3          # la loss doit baisser
```

Si le script s'est arrêté (coupure, redémarrage) : relancer la même commande dans tmux, il reprend
où il en était.

```bash
tmux new -s weekend
cd ~/village_sim && source .venv/bin/activate
bash scripts/weekend.sh 2>&1 | tee -a runs/weekend.log
```

## Tout récupérer à la fin (sur ta machine)

Les runs, les évaluations, les rapports, le dataset, et des modèles seulement les adaptateurs LoRA
et les courbes. Les modèles complets (`merged/`, 2 à 18 Go chacun) et les checkpoints restent sur le
serveur.

```bash
cd ~/village_sim
rsync -avz --partial village:village_sim/runs/ runs/
rsync -avz --partial village:village_sim/data/ data/
rsync -avz --partial --exclude merged --exclude checkpoints village:village_sim/models/ models/
```

`rsync` reprend un transfert coupé : relancer la même commande suffit. Puis, en local :

```bash
cat runs/weekend.status                                    # ce qui a marché, ce qui a échoué
cat data/v1/stats.json                                     # le dataset : exemples par tâche, rejets
ls runs/eval/reports/
less -S runs/eval/reports/behaviour_missing_coin_101.txt   # comportement, une colonne par run (dans l'ordre alphabétique des dossiers de runs/eval/)
cat runs/eval/reports/divergence_missing_coin_101.txt      # écart entre les histoires
less runs/eval/Qwen3.5-2B-v1/*_missing_coin_101_*_1/interviews/default/report.md   # interviews d'un modèle
python scripts/compare_interviews.py runs/eval/teacher/*_missing_coin_101_*_1 \
    runs/eval/Qwen3.5-2B-v1/*_missing_coin_101_*_1 runs/eval/Qwen3.5-2B-base/*_missing_coin_101_*_1
python scripts/timeline.py runs/eval/Qwen3.5-2B-v1/*_missing_coin_101_*_1 | less  # une partie d'un élève
```

Pour un modèle complet en local (par exemple le 2B, environ 4 Go) :

```bash
rsync -avz --partial village:village_sim/models/Qwen3.5-2B-v1/merged/ models/Qwen3.5-2B-v1/merged/
```
