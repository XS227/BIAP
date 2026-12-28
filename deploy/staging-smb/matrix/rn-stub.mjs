// Stand-ins for React Native storage: the test token comes from the environment, everything else is empty.
const mem = new Map([['accessToken', process.env.STAGING_TOKEN || '']]);
const AsyncStorage = {
  getItem: async (k) => mem.get(k) ?? null, setItem: async (k, v) => { mem.set(k, v); }, removeItem: async (k) => { mem.delete(k); },
  multiGet: async (ks) => ks.map((k) => [k, mem.get(k) ?? null]), multiSet: async (es) => { es.forEach(([k, v]) => mem.set(k, v)); }, multiRemove: async (ks) => { ks.forEach((k) => mem.delete(k)); },
};
export default AsyncStorage;
export const Platform = { OS: 'android', select: (o) => o.android ?? o.default };
export const expoConfig = { version: '0.0.0' };
export const Constants = { expoConfig };
