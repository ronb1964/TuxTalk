"""Long audio cut into pieces at its quiet moments, for an engine that takes
only so much at once: Transcribe a File's half-minute pieces
(file_transcribe), and a long dictation sent to Parakeet on the graphics
card in pieces its memory holds (parakeet_gpu)."""
import numpy as np


def cut_points(audio, sample_rate, min_s, max_s):
    """(start, end) sample indexes of the pieces, end exclusive. Each piece
    is at most *max_s* long and ends in the quietest half second between
    *min_s* and *max_s*; the last one takes whatever is left.

    Half a second, not the single quietest moment: a comma's short pause can
    be as quiet as the gap between two sentences, and cutting there splits a
    sentence. Averaged over half a second, the longer gap wins."""
    frame = sample_rate // 20
    smooth = np.ones(9) / 9           # nine 50 ms frames
    pieces, start, n = [], 0, len(audio)
    while n - start > max_s * sample_rate:
        lo, hi = start + min_s * sample_rate, start + max_s * sample_rate
        frames = (hi - lo) // frame
        energy = np.square(audio[lo:lo + frames * frame].reshape(frames, frame)).mean(axis=1)
        # Divided by the same average of ones: "same" pads the ends with
        # zeros, which would make the window's edges look quieter than they are.
        energy = (np.convolve(energy, smooth, mode="same")
                  / np.convolve(np.ones_like(energy), smooth, mode="same"))
        cut = lo + int(np.argmin(energy)) * frame + frame // 2
        pieces.append((start, cut))
        start = cut
    if n > start:
        pieces.append((start, n))
    return pieces
