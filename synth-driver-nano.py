import serial
import numpy as np
import sounddevice as sd
import time

# --- CONFIGURATION ---
ARDUINO_PORT = 'COM8'  # Change to your port (e.g., '/dev/ttyACM0' on Linux)
BAUD_RATE = 115200

try:
    # We are opening the port with an aggressive timeout to ensure we don't get stuck waiting for data
    ser = serial.Serial(ARDUINO_PORT, BAUD_RATE, timeout=0.05)
    ser.flushInput() # Clear any existing data in the buffer
except Exception as e:
    print(f"CONNECTION ERROR: Could not open {ARDUINO_PORT} port! Details: {e}")
    exit()

# --- SYNTH & SEQUENCER STATE ---
SAMPLE_RATE = 44100
target_freq = 440.0
current_freq = 440.0
wave_type = 0
is_running = False

# Thread-safe state variables (updated by serial thread, read by audio thread)
step_pots = [0, 0, 0, 0]
bpm = 120.0

# Sample-based timer variables (Hardware clock that prevents noise)
sample_counter = 0
current_step = 0

# --- BULLETPROOF AUDIO ENGINE ---
def audio_callback(outdata, frames, time_info, status):
    global phase, current_freq, target_freq, wave_type, is_running
    global sample_counter, current_step, step_pots, bpm
    
    # If sounddevice reports an error status, print it (but don't crash)
    if status:
        print(status)
        
    if is_running:
        # Smooth change between notes (Glide/Portamento)
        current_freq = current_freq + (target_freq - current_freq) * 0.2
        
        # Evaluate the number of samples per step based on the current BPM
        # (60 seconds / BPM / 2 beats) * Sampling Rate
        samples_per_step = int((60.0 / bpm / 2.0) * SAMPLE_RATE)
        
        # Create the output audio buffer
        out_buffer = np.zeros(frames)
        
        for i in range(frames):
            # Hardware clock
            sample_counter += 1
            if sample_counter >= samples_per_step:
                sample_counter = 0
                current_step = (current_step + 1) % 4
                
                # Update the target frequency based on the active step's potentiometer value
                active_pot = step_pots[current_step]
                target_freq = 100.0 + (active_pot / 1023.0) * 800.0
            
            # Time step
            t = sample_counter / SAMPLE_RATE
            
            # Mathematical wave generation based on the selected wave type
            if wave_type == 0:   # Sine
                val = np.sin(2 * np.pi * current_freq * t)
            elif wave_type == 1: # Triangle
                val = 2.0 * np.abs(2.0 * (t * current_freq - np.floor(t * current_freq + 0.5))) - 1.0
            elif wave_type == 2: # Sawtooth
                val = 2.0 * (t * current_freq - np.floor(0.5 + t * current_freq))
            else:                # Square
                val = 1.0 if np.sin(2 * np.pi * current_freq * t) >= 0 else -1.0
                
            out_buffer[i] = val
            
        # Export the sound with a reasonable volume level (0.12) to prevent clipping
        outdata[:, 0] = 0.12 * out_buffer
    else:
        outdata.fill(0)
        sample_counter = 0

# We are starting the sound block with a block size of 512 samples
stream = sd.OutputStream(channels=1, callback=audio_callback, samplerate=SAMPLE_RATE, blocksize=512)
stream.start()

print("==========================================================")
print("      Synth Driver for Arduino Nano - Python Edition      ")
print("==========================================================")

btn_was_released = True
last_print_time = time.time()

# --- DEFENSIVE DATA READING LOOP ---
try:
    while True:
        # Control if there is data waiting in the serial buffer before trying to read it
        if ser.in_waiting > 0:
            try:
                # Just read the last line safely without blocking (with a timeout) and handle any potential decoding issues
                raw_data = ser.readline()
                
                # Decode the raw data and strip any whitespace using strip(), while ignoring any decoding errors that might occur due to incomplete data
                line = raw_data.decode('utf-8', errors='ignore').strip()
                
                if not line:
                    continue
                    
                parts = line.split(',')
                # We expect exactly 7 parts: 4 step pots, 1 BPM pot, 1 wave pot, and 1 button value. If we don't get that, we skip this line.
                if len(parts) != 7:
                    continue
                    
                s1, s2, s3, s4, bpm_pot, wave_pot, btn_val = map(int, parts)
                
                # Update the global state variables in a thread-safe manner (since they are only updated here and read in the audio thread, we don't need locks)
                step_pots = [s1, s2, s3, s4]
                bpm = 60.0 + (bpm_pot / 1023.0) * 180.0
                
                # Protection for wave type selection to ensure we don't get out-of-range values (since the potentiometer can be noisy, we use ranges instead of direct mapping)
                if wave_pot < 256:    wave_type = 0
                elif wave_pot < 512:  wave_type = 1
                elif wave_pot < 768:  wave_type = 2
                else:                 wave_type = 3
                
                # Button debouncing (Instant press-release detection)
                if btn_val == 0 and btn_was_released:
                    is_running = not is_running
                    btn_was_released = False
                elif btn_val == 1:
                    btn_was_released = True
                    
            except (ValueError, IndexError, UnicodeDecodeError):
                # Continue to the next iteration if there was an error parsing the line (e.g., incomplete data, non-integer values, etc.)
                continue

        # Update the terminal output at a reasonable rate (10 times per second)
        if is_running and (time.time() - last_print_time > 0.1):
            visual = ["_"] * 4
            visual[current_step] = "█"
            print(f"BPM: {int(bpm)} | Step: {' '.join(visual)} | Wave: {wave_type} ", end="\r")
            last_print_time = time.time()
            
        time.sleep(0.001)

except KeyboardInterrupt:
    print("\nClosing...")
finally:
    # Closing safely: Stop the audio stream, close the serial connection, and print a final message
    stream.stop()
    stream.close()
    ser.close()
    print("System closed safely.")