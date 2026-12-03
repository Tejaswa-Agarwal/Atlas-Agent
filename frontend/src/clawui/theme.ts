// Adapted from ClawUI src/ui/theme.ts (MIT).
export type ThemeName = 'atlas' | 'slate' | 'paper';
export type ThemeMode = 'system' | 'light' | 'dark';

export const themeModes: ThemeMode[] = ['system', 'light', 'dark'];
export const palettes: Record<ThemeName, string> = {atlas: 'Ember', slate: 'Slate', paper: 'Paper'};

export function parseThemeSelection(name: string | null, mode: string | null) {
  return {
    name: name === 'slate' || name === 'paper' ? name : 'atlas' as ThemeName,
    mode: mode === 'light' || mode === 'dark' ? mode : 'system' as ThemeMode,
  };
}

export function resolveTheme(name: ThemeName, mode: ThemeMode): {palette: string; appearance: 'light' | 'dark'} {
  const appearance = mode === 'system' ? (matchMedia('(prefers-color-scheme: light)').matches ? 'light' : 'dark') : mode;
  return {palette: name === 'atlas' ? appearance : appearance === 'light' ? name + '-light' : name, appearance};
}
