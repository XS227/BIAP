import { useState } from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';
import { CameraView, useCameraPermissions } from 'expo-camera';
import { Brand, Radius, Spacing } from '@/constants/theme';

/** Camera scanner for invoice QR codes and barcodes. It only hands the decoded TEXT to the caller; no image is kept or uploaded. */
export default function AccountingScanner({ onPayload, onClose }: { onPayload: (text: string) => void; onClose: () => void }) {
  const [permission, request] = useCameraPermissions();
  const [last, setLast] = useState('');
  if (!permission) return <View style={styles.box}><Text style={styles.msg}>Checking camera access…</Text></View>;
  if (!permission.granted) {
    return <View style={styles.box}><Text style={styles.msg}>Camera access is needed to scan a QR code or barcode. Nothing is recorded or stored.</Text>
      <Pressable style={styles.btn} onPress={() => { void request(); }}><Text style={styles.btnText}>Allow camera</Text></Pressable>
      <Pressable onPress={onClose}><Text style={styles.link}>Cancel</Text></Pressable></View>;
  }
  return <View style={styles.box}>
    <CameraView style={styles.camera} facing="back"
      barcodeScannerSettings={{ barcodeTypes: ['qr', 'ean13', 'ean8', 'code128', 'code39', 'pdf417', 'datamatrix', 'aztec'] }}
      onBarcodeScanned={(r: { data: string }) => { if (r.data && r.data !== last) { setLast(r.data); onPayload(r.data); } }} />
    <Text style={styles.msg}>Point the camera at the invoice QR code or barcode.{last ? ' Code read.' : ''}</Text>
    <Pressable onPress={onClose}><Text style={styles.link}>Done</Text></Pressable>
  </View>;
}

const styles = StyleSheet.create({
  box: { borderRadius: Radius.md, padding: Spacing.three, gap: 10, alignItems: 'center' },
  camera: { width: '100%', height: 260, borderRadius: Radius.md, overflow: 'hidden' },
  msg: { fontSize: 11, textAlign: 'center', color: '#64748b' },
  btn: { backgroundColor: Brand.primary, borderRadius: Radius.sm, paddingVertical: 10, paddingHorizontal: 18 },
  btnText: { color: '#fff', fontWeight: '800' }, link: { color: Brand.primary, fontWeight: '800', fontSize: 12 },
});
