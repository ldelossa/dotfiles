#!/bin/bash

if [[ $1 == "dark" ]]
then
    unlink ~/.config/k9s/skins/skin.yaml
    ln -s ~/.config/k9s/skins/skin-dark.yaml ~/.config/k9s/skins/skin.yaml

    kitty +kitten themes --cache-age -1 --reload-in=all Dark-theme

    ~/.config/sway/vscode_theme_switch --dark

    exit
fi

if [[ $1 == "light" ]]
then

    unlink ~/.config/k9s/skins/skin.yaml
    ln -s ~/.config/k9s/skins/skin-light.yaml ~/.config/k9s/skins/skin.yaml

    kitty +kitten themes --cache-age -1 --reload-in=all Light-theme

    ~/.config/sway/vscode_theme_switch --light

    exit
fi
