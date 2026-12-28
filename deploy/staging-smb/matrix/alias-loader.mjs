// Lets plain Node run the app's TypeScript libraries unchanged: maps the "@/" alias to src/ and replaces the two React Native packages with tiny stand-ins.
import { pathToFileURL } from 'node:url';
import { existsSync } from 'node:fs';
import { resolve as pathResolve } from 'node:path';
const SRC = pathResolve(process.env.MOBILE_SRC || 'mobile-global/src');
const STUB = pathToFileURL(pathResolve(new URL('./rn-stub.mjs', import.meta.url).pathname)).href;
export async function resolve(specifier, context, next) {
  if (specifier === '@react-native-async-storage/async-storage' || specifier === 'expo-constants' || specifier === 'react-native') return { url: STUB, shortCircuit: true };
  if (specifier.startsWith('@/')) {
    const base = pathResolve(SRC, specifier.slice(2));
    for (const ext of ['.ts', '.tsx', '/index.ts']) if (existsSync(base + ext)) return { url: pathToFileURL(base + ext).href, shortCircuit: true };
  }
  return next(specifier, context);
}
