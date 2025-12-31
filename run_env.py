"""Run relay server and multiple test clients."""

import subprocess
import time
import sys
import argparse
import os

def main():
    parser = argparse.ArgumentParser(description="Run Relay Server and Test Clients")
    parser.add_argument("--clients", type=int, default=2, help="Number of client instances to launch")
    parser.add_argument("--no-server", action="store_true", help="Do not start the relay server (clients only)")
    parser.add_argument("--server-only", action="store_true", help="Run only the relay server")
    
    args = parser.parse_args()

    # Paths
    base_dir = os.path.dirname(os.path.abspath(__file__))
    server_dir = os.path.join(base_dir, "relay_server")
    client_dir = os.path.join(base_dir, "test_client")

    processes = []

    try:
        # Start Server
        if not args.no_server:
            print(f"🚀 Starting Relay Server...")
            # Run server in current console (so we see logs)
            server_process = subprocess.Popen(
                ["python", "-m", "poetry", "run", "python", "-m", "relay_server.main"],
                cwd=server_dir,
            )
            processes.append(server_process)
            
            if args.server_only:
                print("Server started. Press Ctrl+C to stop.")
                server_process.wait()
                return

            # Give server a moment to spin up
            print("Waiting for server to initialize...")
            time.sleep(2)

        # Start Clients - each in its own terminal window
        if not args.server_only:
            print(f"🎮 Starting {args.clients} Client(s)...")
            for i in range(args.clients):
                print(f"  - Launching Client {i+1} in new window...")
                
                # Use 'start' command on Windows to open new terminal windows
                # This gives each pygame window its own display context
                if sys.platform == "win32":
                    # start /B runs without new window, start without /B opens new window
                    subprocess.Popen(
                        f'start "Test Client {i+1}" cmd /c "cd /d {client_dir} && python run_client.py"',
                        shell=True
                    )
                else:
                    # On Linux/Mac, use appropriate terminal emulator
                    subprocess.Popen(
                        ["python", "run_client.py"],
                        cwd=client_dir,
                    )
                
                # Stagger client starts
                time.sleep(0.5)

        print(f"\n✅ Environment Running!")
        print("Server running in this window. Clients in separate windows.")
        print("Press Ctrl+C to stop server.")
        
        # Wait for server process
        if not args.no_server and processes:
            processes[0].wait()

    except KeyboardInterrupt:
        print("\n🛑 Stopping server...")
    finally:
        # Cleanup server
        for p in processes:
            p.terminate()
        print("Server shutdown complete.")
        print("Note: Close client windows manually or they will close when server stops.")

if __name__ == "__main__":
    main()
