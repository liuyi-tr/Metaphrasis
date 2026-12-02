# Metaphrasis : démarrage rapide

[English (guide complet)](../README.md) · [简体中文 (guide complet)](../README.zh-CN.md)

Metaphrasis est un petit outil pour Windows 10 / 11.

- Un texte à l'écran que vous ne comprenez pas : entourez-le avec la souris, il est traduit sur place.
- Un message que vous venez d'écrire : appuyez sur une touche, il passe dans la langue de votre interlocuteur.

Il fonctionne avec votre propre clé d'API d'IA, de n'importe quelle langue vers n'importe quelle langue.

## Démarrer en trois étapes

1. **Télécharger.** Récupérez `Metaphrasis-<version>-win64.zip` dans [Releases](../../../releases/latest), décompressez-le où vous voulez, puis double-cliquez sur `start.bat`. Rien n'est installé ; supprimer le dossier suffit pour le désinstaller. Une petite icône apparaît en bas à droite de l'écran.
2. **Saisir la clé.** Faites un clic droit sur cette icône, ouvrez **API provider**, cliquez sur l'entreprise d'IA que vous utilisez et collez sa clé.
3. **Utiliser.**
   - **Alt + ~** : entourez avec la souris le texte que vous ne comprenez pas.
   - **Alt + 1** : écrivez votre message dans votre langue dans une zone de saisie, puis appuyez.

## Choisir les langues

Faites un clic droit sur l'icône. **Target language** : la langue dans laquelle le texte de l'écran est traduit (l'anglais au départ ; choisissez **Français**). **Convert typed text to** : la langue dans laquelle vos messages sont convertis.

## Bon à savoir

- Sur un clavier américain, `~` est la touche située sous Échap. Si Alt + ~ ne réagit pas sur votre clavier, choisissez une autre combinaison : ouvrez `config.ini` dans le dossier `app`, remplacez la ligne `capture = Alt+~` sous `[hotkey]` (par exemple par `capture = Ctrl+Alt+T`), puis redémarrez le programme.
- Les menus du programme sont en anglais (ils existent aussi en chinois, en japonais et en coréen).
- Cette page n'est qu'un démarrage rapide. Modèles, coûts, réglages, confidentialité et dépannage : voir le [guide complet (en anglais)](../README.md).
