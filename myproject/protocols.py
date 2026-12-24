"""Single source of truth for supported proxy URI schemes and mixed.txt exclusions."""

PROTOCOLS: tuple[str, ...] = (
    'vmess',
    'vless',
    'ss',
    'trojan',
    'hysteria2',
    'hysteria',
    'tuic',
    'juicity',
    'socks',
    'anytls',
)

ALIASES: dict[str, str] = {'hy2': 'hysteria2'}

# singtools' subscription parser rejects these schemes during content-type detection
# (yaml unmarshal of the first line), so keep them in their per-protocol files only.
MIXED_EXCLUDED_PROTOCOLS = frozenset({'socks', 'anytls', 'juicity'})
