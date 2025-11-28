from RealtimeSTT import AudioToTextRecorder

if __name__ == '__main__':
    recorder = AudioToTextRecorder()
    while True:
        input("Press Enter to start recording...")
        recorder.start()
        input("Press Enter to stop recording...")
        recorder.stop()
        print("Transcription: ", recorder.text())