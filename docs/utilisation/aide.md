# Obtenir de l'aide

Quelque chose ne marche pas ? Le [forum de Pepit](https://avrobb.org/forum/15-pepit) est là pour ça. Deux outils de Pepit permettent de décrire le problème sans que personne n'ait besoin d'accéder à votre PC.

## Le rapport de diagnostic

Menu de l'icône Pepit (barre du haut) → **« Rapport de diagnostic (pour le forum)… »**. Pepit rassemble ce qu'il faut pour vous aider :

- sa version, et comment il est installé ;
- le système, Python, les outils (avrdude, PlatformIO) et l'accès aux cartes (assistant « Autoriser », groupes `plugdev` et `dialout`) ;
- le profil chargé et son erreur éventuelle, la liaison avec X-Plane et l'avion chargé, l'état de chaque carte du profil ;
- les cartes détectées et, pour un Arduino au programme générique, sa présentation (version du programme, écran, entrées) ;
- les périphériques USB branchés et leur accès ;
- la fin du journal de la page Simulateur.

Le texte s'affiche avant d'être copié : relisez-le, retirez-en ce que vous voulez, puis **Copier** et collez-le dans votre message. Rien de personnel n'y figure : votre dossier personnel est remplacé par `~`, et ni le numéro de série des périphériques ni votre nom d'utilisateur n'y apparaissent.

## La console série d'un Arduino

Pour une carte au programme générique Pepit (Nano, D1 mini), la page Cartes montre une **console série** : les lignes que la carte envoie (← ) et celles que Pepit lui envoie (→ ). Par défaut, l'état des entrées (`E …`), répété chaque seconde, ne s'affiche que quand il change.

On peut aussi lui écrire une ligne : `?` lui demande de se présenter. Sa réponse, par exemple

```
PEPIT NANO 2 entrees=0,2,4-5,12-14 ecran=aucun carte=d1mini
```

dit la version de son programme, les broches qu'elle lit et l'écran qu'elle a trouvé (`aucun` : pas de module I2C ; `i2c:27` : module à l'adresse 0x27 ; `direct` ou `st7920` : écran branché en direct, réglé dans la section « Écran »). Le protocole complet est décrit en tête de `arduino/pepit_nano/pepit_nano.ino`.
