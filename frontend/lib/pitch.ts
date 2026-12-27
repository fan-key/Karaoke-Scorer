const MIN_HZ = 65;
const MAX_HZ = 1050;
const WINDOW = 0.043; // seconds compared at each lag
const MAX_APERIODICITY = 0.2; // above this it is noise, breath or several sounds at once

/** The pitch of a single voice as a MIDI number, from the newest samples (YIN algorithm). */
export function detectPitch(samples: Float32Array, sampleRate: number): number | null {
  const maxLag = Math.ceil(sampleRate / MIN_HZ);
  const minLag = Math.floor(sampleRate / MAX_HZ);
  const size = Math.min(Math.round(WINDOW * sampleRate), samples.length - maxLag - 1);
  const from = samples.length - size - maxLag - 1;

  // How much the sound differs from itself one lag later, relative to all shorter lags.
  const difference = new Float32Array(maxLag + 2).fill(1);
  let total = 0;
  for (let lag = 1; lag <= maxLag + 1; lag++) {
    let sum = 0;
    for (let i = from; i < from + size; i++) {
      const d = samples[i] - samples[i + lag];
      sum += d * d;
    }
    total += sum;
    if (total > 0) difference[lag] = (sum * lag) / total;
  }

  for (let lag = minLag; lag <= maxLag; lag++) {
    if (difference[lag] >= MAX_APERIODICITY) continue;
    while (lag < maxLag && difference[lag + 1] < difference[lag]) lag++;
    // The true period usually falls between two samples.
    const [a, b, c] = [difference[lag - 1], difference[lag], difference[lag + 1]];
    const curve = a - 2 * b + c;
    const period = lag + (curve > 0 ? (a - c) / (2 * curve) : 0);
    return 69 + 12 * Math.log2(sampleRate / period / 440);
  }
  return null;
}

export function levelDb(samples: Float32Array): number {
  let sum = 0;
  for (const s of samples) sum += s * s;
  return 10 * Math.log10(sum / samples.length + 1e-10);
}
