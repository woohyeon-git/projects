import sys                                                                      
import time                                                                     
import struct                                                                   
import mmap                                                                     
import posix_ipc                                                                
                                                                                
# Configuration                                                                 
SHM_NAME = "/drive_shm"                                                         
SEM_NAME = "/drive_sem"                                                         
SHM_SIZE = 8  # Two Integers (4 bytes each) = 8 bytes                           
                                                                                
def get_valid_integer(prompt, min_val, max_val):                                
    """                                                                         
    Helper function to enforce integer input within a specific range.           
    """                                                                         
    while True:                                                                 
        try:                                                                    
            val = int(input(prompt))                                            
            if min_val <= val <= max_val:                                       
                return val                                                      
            else:                                                               
                print(f"Error: Value must be between {min_val} and {max_val}.") 
        except ValueError:                                                      
            print("Error: Input must be a valid integer.")                      
                                                                                
def main():                                                                     
    shm = None                                                                  
    sem = None                                                                  
    mm = None                                                                   
                                                                                
    try:                                                                        
        # 1. Create Shared Memory (O_CREX raises error if it already exists)    
        shm = posix_ipc.SharedMemory(SHM_NAME, flags=posix_ipc.O_CREX, size=SHM_SIZE)                                                                           
                                                                                
        # 2. Map Memory (mmap)                                                  
        mm = mmap.mmap(shm.fd, shm.size)                                        
                                                                                
        # 3. Create Semaphore (Initial value 1 = Unlocked/Available)            
        sem = posix_ipc.Semaphore(SEM_NAME, flags=posix_ipc.O_CREX, initial_value=1)                                                                            
                                                                                
        print(f"--- Writer Setup Complete (SHM: {SHM_NAME}) ---")               
        print("Data integrity is protected by Semaphore.")                      
                                                                                
        # Initialize memory with 0, 0                                           
        mm.seek(0)                                                              
        mm.write(struct.pack('ii', 0, 0))                                       
                                                                                
        while True:                                                             
            print("\n--- New Command ---")                                      
            # Note: Program execution BLOCKS here while waiting for user input. 
            speed = get_valid_integer("Enter Speed (0-100): ", 0, 100)          
            angle = get_valid_integer("Enter Angle (0-180): ", 0, 180)          
                                                                                
            print("Acquiring lock...", end='', flush=True)                      
                                                                                
            # --- CRITICAL SECTION START ---                                    
            sem.acquire()  # Lock the semaphore (Wait if busy)                  
            try:                                                                
                mm.seek(0)                                                      
                # Pack two integers ('ii') -> binary data                       
                mm.write(struct.pack('ii', speed, angle))                       
            finally:                                                            
                sem.release()  # Unlock the semaphore                           
            # --- CRITICAL SECTION END ---                                      
                                                                                
            print(" Done. Data Updated.")                                       
                                                                                
    except posix_ipc.ExistentialError:                                          
        print("Error: Shared memory or Semaphore already exists from a previous run.")                                                                          
        print("Fix: Run 'rm /dev/shm/sem.drive_sem /dev/shm/drive_shm' or reboot.")                                                                             
    except KeyboardInterrupt:                                                   
        print("\nWriter stopping...")                                           
    finally:                                                                    
        # Cleanup Resources                                                     
        if mm: mm.close()                                                       
        if shm: shm.unlink()  # Destroy shared memory                           
        if sem: sem.unlink()  # Destroy semaphore                               
        print("Resources cleaned up.")                                          
                                                                                
if __name__ == "__main__":                                                      
    main()                
