# Guide serveur : du clone à la première simulation

Commandes à copier-coller, étape par étape. Remplacer `<user>` et `<ip-du-serveur>` une seule fois,
à l'étape 1 ; toutes les autres commandes se collent telles quelles.

Serveur : une NVIDIA L20 (46 Go), 47 Go de RAM, pas de swap, Ubuntu. Modèle professeur :
Qwen3.6-35B-A3B en FP8, servi par vLLM, thinking désactivé.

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
curl -LsSf https://astral.sh/uv/install.sh | sh
source ~/.local/bin/env
```

## Étape 3 : sur le serveur, cloner et installer le projet

```bash
cd ~
git clone https://github.com/GabrielPlayeur/village_sim.git
cd village_sim
uv venv --python 3.12 .venv
source .venv/bin/activate
uv pip install -e ".[dev]"
pytest -q                   # attendu : tous les tests passent
```

Si le dépôt est privé, git demande un identifiant : ton nom GitHub, et un *personal access token*
comme mot de passe. Sinon : `gh auth login`.

## Étape 4 : sur le serveur, environnement vLLM séparé

vLLM installe PyTorch et CUDA : il vaut mieux ne pas le mélanger avec le projet.

```bash
uv venv --python 3.12 ~/vllm-env
source ~/vllm-env/bin/activate
uv pip install -U "vllm>=0.17" --torch-backend auto
vllm --version
```

## Étape 5 : sur le serveur, télécharger le modèle (environ 37 Go)

Dans tmux, pour que le téléchargement survive à une déconnexion.

```bash
tmux new -s download
source ~/vllm-env/bin/activate
hf download Qwen/Qwen3.6-35B-A3B-FP8
# si "hf" est introuvable : huggingface-cli download Qwen/Qwen3.6-35B-A3B-FP8
```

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

## Étape 9 : sur ta machine, les événements et leurs backstories

Pas besoin du serveur. Douze brouillons sont déjà dans `config/events/drafts/`. Pour en générer
d'autres (les seeds 1 à 10 et 101-102 sont déjà pris) :

```bash
cd ~/village_sim && source .venv/bin/activate
python scripts/build_village.py --seed 11 --count 20
python scripts/event_diversity.py config/events/drafts/*.yaml config/events/*.yaml
```

Puis, pour chaque brouillon :

```bash
python scripts/backstory_prompt.py config/events/drafts/dragon_6.yaml > prompt.txt
# donner prompt.txt à l'IA, coller sa réponse dans config/events/drafts/dragon_6.yaml
# (sans les lignes ```yaml et ```)
python scripts/build_village.py --check config/events/drafts/dragon_6.yaml
git mv config/events/drafts/dragon_6.yaml config/events/
```

Une fois les brouillons complétés, vérifier la diversité des textes et publier :

```bash
python scripts/event_diversity.py config/events/*.yaml
git add config/events && git commit -m "Written events" && git push
```

Sur le serveur, `cd ~/village_sim && git pull` récupère ensuite les nouveaux événements.
Détails : [backstories.md](backstories.md).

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

---

## À ne pas oublier

- Garder les fenêtres tmux `vllm` et `run` ouvertes. `tmux ls` liste les sessions en cours.
- Les parties pilotes restent dans `runs/pilot/` et n'entrent jamais dans le dataset ;
  `scripts/rerender.py` les refuse de toute façon.
- Noter la sortie de `check_model.py` et le résumé du pilote `rumor` : ils servent à ajuster les
  prompts et les limites de tokens (512 et 1 200) d'après de vrais chiffres.
