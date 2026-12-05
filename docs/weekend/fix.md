# Relancer l'entraînement des élèves sur le serveur

## Deuxième relance (5 décembre) : mémoire du GPU

La première relance a planté par manque de mémoire GPU (`CUDA out of memory`) pour le 0,8B, le 2B
et le 4B : quatre exemples à la fois ne tiennent pas dans la L20. Le code entraîne maintenant un
exemple à la fois (même résultat, même nombre de pas). Le 9B, qui tournait déjà ainsi, marchait.

Si tu as déjà fait les étapes 1 à 3 une fois, il suffit de :

1. sur ta machine : `cd village_sim && git pull && git push village master`
   (le push ne gêne pas le script en cours) ;
2. sur le serveur : vérifier `grep -n "grad-accum.*default=16" scripts/train_student.py` (une ligne attendue) ;
3. arrêter le script en cours et le relancer, comme à l'étape 4 ci-dessous. L'entraînement du
   9B en cours est perdu ; le script recommence par le 0,8B ;
4. 20 minutes après, faire les vérifications de l'étape 5.

Sinon, suivre toutes les étapes ci-dessous.

## Première relance (4 décembre)

Les runs du professeur et le dataset sont faits. Les quatre entraînements ont échoué, pour deux
raisons, toutes deux corrigées dans le code sur GitHub :

- 0,8B et 2B : transformers voulait télécharger des noyaux de calcul depuis huggingface.co, qui
  est injoignable depuis le serveur. Il utilise maintenant les noyaux du paquet
  `flash-linear-attention` (installé depuis le miroir PyPI), ou à défaut du PyTorch pur.
- 4B et 9B : leur template de chat ouvre un bloc `<think>` ; l'entraînement le désactive
  maintenant, comme à l'évaluation.

Il faut donc : récupérer le code sur ta machine, l'envoyer au serveur par SSH (le serveur ne peut
pas joindre GitHub), puis relancer le script. Environ 15 minutes de ton temps.

### Ce qu'il te faut

- Un accès en lecture au dépôt GitHub `GabrielPlayeur/village_sim`.
- Ta connexion SSH au serveur (celle que tu utilises d'habitude). Dans les commandes ci-dessous,
  remplace `<serveur>` par ce que tu tapes après `ssh`, par exemple `root@1.2.3.4`.
- Git sur ta machine.

### 1. Sur ta machine : récupérer le code

La première fois :

```bash
git clone https://github.com/GabrielPlayeur/village_sim.git
cd village_sim
```

Si tu as déjà le dépôt : `cd village_sim && git checkout master && git pull`.

Vérifier que tu as le correctif :

```bash
git log --oneline -3          # le premier commit parle de l'entraînement des élèves
grep -c "enable_thinking=False" scripts/train_student.py    # attendu : 2
```

### 2. Sur le serveur : s'assurer que le dépôt accepte le push

```bash
ssh <serveur>
cd ~/village_sim
git config receive.denyCurrentBranch          # attendu : updateInstead
git status --short scripts docs src config    # attendu : rien
```

- Si la première commande n'affiche rien :
  `git config receive.denyCurrentBranch updateInstead`.
- Si la seconde affiche des fichiers modifiés (par exemple après une correction à la main avec
  `sed`) : `git checkout -- scripts docs src config`. Les dossiers `runs/`, `data/` et
  `models/` ne sont pas suivis par git : ils ne sont pas touchés.

### 3. Sur ta machine : envoyer le code au serveur

```bash
cd village_sim
git remote add village <serveur>:village_sim
git push village master
```

`git remote add` ne se fait qu'une fois ; ensuite `git push village master` suffit. Si tu te
connectes avec un port particulier (`ssh -p 2222 root@1.2.3.4`), l'adresse s'écrit
`ssh://root@1.2.3.4:2222/~/village_sim`.

Si le push est refusé :

- `Working directory has unstaged changes` : refaire l'étape 2 (`git checkout -- ...`).
- `non-fast-forward` : vérifier que tu es bien sur `master` à jour (`git pull`), puis repousser.

Vérifier sur le serveur :

```bash
ssh <serveur> 'cd ~/village_sim && git log --oneline -1 && grep USE_HUB_KERNELS scripts/weekend.sh'
```

### 4. Sur le serveur : relancer le script

D'abord arrêter l'ancien s'il tourne encore :

```bash
ssh <serveur>
cd ~/village_sim
tail -5 runs/weekend.status       # la dernière ligne dit où il en est
tmux ls                           # une session "weekend" ?
tmux attach -t weekend            # si oui : Ctrl-c pour l'arrêter, puis taper exit
```

Puis le relancer dans une nouvelle session tmux :

```bash
tmux new -s weekend
cd ~/village_sim && source .venv/bin/activate
bash scripts/weekend.sh 2>&1 | tee -a runs/weekend.log
```

Pour te détacher sans l'arrêter : `Ctrl-b` puis `d`. Tu peux te déconnecter, il continue.

Le script saute tout ce qui est déjà fait (runs du professeur, évaluation du professeur, dataset,
évaluations des modèles de base finies). Il relance d'abord le modèle professeur environ 10
minutes pour sa vérification, puis entraîne les élèves du plus petit au plus grand ; chaque élève
entraîné est évalué juste après.

### 5. Vérifier que l'entraînement démarre (20 minutes après la relance)

```bash
cd ~/village_sim
tail -5 runs/weekend.status       # attendu : "phase 6: Qwen3.5-0.8B", sans FAILED après
grep -i "flash-linear\|WARNING" runs/weekend.status   # rien = les noyaux rapides sont installés
tail -c 300 models/Qwen3.5-0.8B-v1.log                # la barre avance : 12/750, 40/750...
nvidia-smi                        # un processus python utilise le GPU
```

- Si la barre reste à `0/750` plus de 10 minutes, ou si `FAILED training` apparaît :
  envoyer à Gabriel `runs/weekend.status` et les 60 dernières lignes du log
  (`tail -60 models/Qwen3.5-0.8B-v1.log`).
- La barre affiche aussi le temps restant estimé (`[05:12<1:20:00]`) : l'envoyer aussi, c'est ce
  qui dit si le 9B aura le temps de finir.

### Si le temps manque

Le script peut être relancé avec moins de travail ; il garde ce qui est fini :

```bash
TRAIN_EXAMPLES=3000 bash scripts/weekend.sh 2>&1 | tee -a runs/weekend.log      # deux fois plus court
STUDENTS="Qwen3.5-0.8B Qwen3.5-2B Qwen3.5-4B" bash scripts/weekend.sh 2>&1 | tee -a runs/weekend.log   # sans le 9B
```

Attention : un élève déjà entraîné n'est pas réentraîné. Changer `TRAIN_EXAMPLES` ne touche que
les élèves pas encore finis.
