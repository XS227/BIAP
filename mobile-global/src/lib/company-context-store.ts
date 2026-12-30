import AsyncStorage from '@react-native-async-storage/async-storage';
import type { ContextChoice } from './company-context.ts';

/** Remembers which company the modules read (listed issuer vs My Company), across navigation and restarts. */
const KEY = 'biap:analysis-context:v1';
let memory: ContextChoice | undefined;
export async function getContextChoice(): Promise<ContextChoice | null> {
  if (memory) return memory;
  try { const v = await AsyncStorage.getItem(KEY); if (v === 'listed' || v === 'company') { memory = v; return v; } } catch { /* default applies */ }
  return null;
}
export async function setContextChoice(v: ContextChoice): Promise<void> {
  memory = v;
  try { await AsyncStorage.setItem(KEY, v); } catch { /* the in-memory choice still applies this session */ }
}
