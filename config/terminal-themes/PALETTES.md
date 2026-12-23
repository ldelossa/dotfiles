# Bundled terminal palettes

Each `Dotfiles …` file in `config/ghostty/themes` is a static set of RGB values, not a copy of a plugin's highlighting code.
The following variants were sampled with the linked Neovim revisions in a clean instance for each variant.
Use the catalog's `mode`, `nvim` and optional `sonokai_style` when checking a palette.
Foreground and background come from `Normal`, selection background from `Visual`, and cursor text reverses the normal colors.
Slots 0 through 15 use the plugin's `g:terminal_color_N` values, with `term_colors` enabled for Catppuccin.
Monokai does not define those slots, so its palettes map the plugin's named colors in this order:

```text
base1  pink  green  yellow  aqua  purple  orange  base7
grey   red   green  yellow  aqua  purple  orange  white
```

| Source at capture | Theme IDs |
|---|---|
| [Shatur/neovim-ayu](https://github.com/Shatur/neovim-ayu/tree/e5a9f0fa2918d6b5f57c21b3ac014314ee5e41c8) | `ayu-dark`, `ayu-mirage`, `ayu-light` |
| [nyoom-engineering/oxocarbon.nvim](https://github.com/nyoom-engineering/oxocarbon.nvim/tree/cd6523a0836d6e8ee823d343149fd06c7b71fdde) | `oxocarbon-dark`, `oxocarbon-light` |
| [miikanissi/modus-themes.nvim](https://github.com/miikanissi/modus-themes.nvim/tree/15ffb5ab6a12f72ee1e8393fe5810d5317da2d3e) | `modus-vivendi`, `modus-operandi` |
| [savq/melange-nvim](https://github.com/savq/melange-nvim/tree/ce42f6b629beeaa00591ba73a77d3eeac4cf28ce) | `melange-dark`, `melange-light` |
| [sainnhe/sonokai](https://github.com/sainnhe/sonokai/tree/87b181cdf2041bf996d74eb392307bd1b631cdbf) | `sonokai`, `sonokai-atlantis`, `sonokai-andromeda`, `sonokai-shusia`, `sonokai-maia`, `sonokai-espresso` |
| [sainnhe/gruvbox-material](https://github.com/sainnhe/gruvbox-material/tree/831b471aa32642bbe0ee746bb972759176ef9383) | `gruvbox-material-dark`, `gruvbox-material-light` |
| [olivercederborg/poimandres.nvim](https://github.com/olivercederborg/poimandres.nvim/tree/a488957d803943a4201ac3b774913fcafa9e6b3a) | `poimandres` |
| [vague-theme/vague.nvim](https://github.com/vague-theme/vague.nvim/tree/73f8aaa866bf3d14dd0b0ab9e48c11794c1cb7ab) | `vague` |
| [catppuccin/nvim](https://github.com/catppuccin/nvim/tree/0fc09c2756ba025daca0ade5134665cadd78c5c9) | `catppuccin-frappe`, `catppuccin-macchiato` |
| [Mofiqul/dracula.nvim](https://github.com/Mofiqul/dracula.nvim/tree/ae752c13e95fb7c5f58da4b5123cb804ea7568ee) | `dracula-soft` |
| [ellisonleao/gruvbox.nvim](https://github.com/ellisonleao/gruvbox.nvim/tree/48262cda6a8a921b159c8ec3e21b48ccd870b7b2) | `gruvbox-light` |
| [rebelot/kanagawa.nvim](https://github.com/rebelot/kanagawa.nvim/tree/bb85e4bfc8d89b0e62c8fa53ccdd13d12e2f77b3) | `kanagawa-dragon`, `kanagawa-lotus` |
| [tanvirtin/monokai.nvim](https://github.com/tanvirtin/monokai.nvim/tree/759be78d722e306e4a3aac9cc0738f1be86a1ab8) | `monokai-pro`, `monokai-soda`, `monokai-ristretto` |
| [rose-pine/neovim](https://github.com/rose-pine/neovim/tree/ff483051a47e27d84bdef47703538df1ed9f4a47) | `rose-pine-moon` |
| [maxmx03/solarized.nvim](https://github.com/maxmx03/solarized.nvim/tree/a8085e29883ddcfb39bd46197eb32ef00df05368) | `solarized-light` |
| [folke/tokyonight.nvim](https://github.com/folke/tokyonight.nvim/tree/590951094a8f0b422b17c45788500fd719de86aa) | `tokyo-night-storm`, `tokyo-night-moon`, `tokyo-night-day` |

See [the inventory](README.md#inventory) for the original GitHub and custom palettes.
