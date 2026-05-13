import sys                                                                      
import gi                                                                       
import time                                                                     
import os                                                                       
import struct                                                                   
import mmap                                                                     
import posix_ipc                                                                
import serial                                                                   
                                                                                
gi.require_version('Gst', '1.0')                                                
from gi.repository import Gst, GLib                                             
import hailo                                                                    
                                                                                
# --- Configuration ---                                                         
HEF_FILE = "yolov8s.hef"                                                        
# Path to the post-processing library                                           
POST_PROCESS_SO = "/usr/lib/aarch64-linux-gnu/hailo/tappas/post_processes/libyolo_hailortpp_post.so"                                                            
                                                                                
# Target classes (COCO ID: 2=Car, 5=Bus, 7=Truck)                               
TARGET_LABELS = {'car', 'bus', 'truck'}                                         
TARGET_IDS = {2, 5, 7}                                                          
                                                                                
# --- Shared Memory Configuration ---                                           
SHM_NAME = "/drive_shm"                                                         
SEM_NAME = "/drive_sem"                                                         
SHM_SIZE = 8  # int(4 bytes) * 2                                                
                                                                                
# --- Serial Port Configuration ---                                             
SERIAL_PORT = "/dev/ttyUSB0" # Check your port name                             
BAUD_RATE = 9600                                                                
                                                                                
class VehicleDetectorIntegrated:                                                
    def __init__(self):                                                         
        # Initialize GStreamer                                                  
        Gst.init(None)                                                          
        self.mainloop = GLib.MainLoop()                                         
        self.pipeline = None                                                    
        self.frame_count = 0                                                    
                                                                                
        # Variable for timing control (1-second interval)                       
        self.last_send_time = 0                                                 
                                                                                
        # Initialize Shared Memory                                              
        self.shm = None                                                         
        self.sem = None                                                         
        self.mm = None                                                          
        self.connect_shared_memory()                                            
                                                                                
        # Initialize Serial Port                                                
        self.ser = None                                                         
        try:                                                                    
            self.ser = serial.Serial(SERIAL_PORT, BAUD_RATE, timeout=1)         
            print(f"�✅ USB Serial Connected: {SERIAL_PORT} @ {BAUD_RATE}")     
            time.sleep(2) # Wait for Arduino reset                              
        except Exception as e:                                                  
            print(f"�❌ Serial Error: {e}")                                     
            print(f"Hint: Run 'sudo chmod 666 {SERIAL_PORT}'")                  
                                                                                
    def connect_shared_memory(self):                                            
        """Wait for the Writer process to start, then connect."""               
        print("Waiting for Writer process (Shared Memory)...")                  
        while True:                                                             
            try:                                                                
                self.shm = posix_ipc.SharedMemory(SHM_NAME)                     
                self.sem = posix_ipc.Semaphore(SEM_NAME)                        
                self.mm = mmap.mmap(self.shm.fd, self.shm.size)                 
                print("Shared Memory Connected.")                               
                break                                                           
            except posix_ipc.ExistentialError:                                  
                time.sleep(1)                                                   
                                                                                
    def read_drive_data(self):                                                  
        """Read Speed and Angle from Shared Memory safely."""                   
        speed, angle = 0, 0                                                     
        if self.mm and self.sem:                                                
            self.sem.acquire() # Lock                                           
            try:                                                                
                self.mm.seek(0)                                                 
                data = self.mm.read(SHM_SIZE)                                   
                speed, angle = struct.unpack('ii', data)                        
            except: pass                                                        
            finally:                                                            
                self.sem.release() # Unlock                                     
        return speed, angle                                                     
                                                                                
    def get_pipeline_string(self):                                              
        """Construct the GStreamer pipeline string."""                          
        return (                                                                
            f"libcamerasrc ! "                                                  
            f"video/x-raw, width=640, height=480, format=RGB ! "                
            f"videoscale ! video/x-raw, width=640, height=640 ! "               
            f"hailonet hef-path={HEF_FILE} ! "                                  
            f"hailofilter so-path={POST_PROCESS_SO} qos=false ! "               
            f"appsink name=hailo_sink emit-signals=true max-buffers=1 drop=true"
        )                                                                       
                                                                                
    def on_new_sample(self, sink):                                              
        """Callback function for processing each frame."""                      
        sample = sink.emit("pull-sample")                                       
        if not sample: return Gst.FlowReturn.ERROR                              
                                                                                
        self.frame_count += 1                                                   
                                                                                
        # 1. Read Drive Data (Speed, Angle)                                     
        speed, angle = self.read_drive_data()                                   
                                                                                
        # 2. Process Hailo Inference Result                                     
        buffer = sample.get_buffer()                                            
        roi = hailo.get_roi_from_buffer(buffer)                                 
        detections = roi.get_objects_typed(hailo.HAILO_DETECTION)               
                                                                                
        detection_flag = 0                                                      
        max_conf = 0.0                                                          
                                                                                
        for detection in detections:                                            
            label = detection.get_label().lower()                               
            conf = detection.get_confidence()                                   
                                                                                
            class_id = -1                                                       
            try: class_id = detection.get_class_id()                            
            except: pass                                                        
                                                                                
            if (label in TARGET_LABELS) or (class_id in TARGET_IDS):            
                detection_flag = 1                                              
                if conf > max_conf:                                             
                    max_conf = conf                                             
                                                                                
        # --- [MODIFIED] Send Data Every 1 Second ---                           
        current_time = time.time()                                              
                                                                                
        # Check if 1 second has passed since the last transmission              
        if current_time - self.last_send_time >= 1.0:                           
            if self.ser and self.ser.is_open:                                   
                try:                                                            
                    # Format: "Speed,Angle,Flag\n"                              
                    msg = f"{speed},{angle},{detection_flag}\n"                 
                    self.ser.write(msg.encode())                                
                                                                                
                    # Update the last sent time                                 
                    self.last_send_time = current_time                          
                                                                                
                    # Print log indicating data was sent                        
                    print(f" [Sent 1Hz] >> {msg.strip()}")                      
                except Exception as e:                                          
                    print(f"Serial Write Fail: {e}")                            
                                                                                
        # Terminal output (still updates every frame for monitoring)            
        print(f"\r{self.frame_count}-th Frame | Spd:{speed} Ang:{angle} Flag:{detection_flag} Conf:{max_conf:.2f}", end="")                                     
        sys.stdout.flush()                                                      
                                                                                
        return Gst.FlowReturn.OK                                                
                                                                                
    def run(self):                                                              
        if not os.path.exists(HEF_FILE) or not os.path.exists(POST_PROCESS_SO): 
            print("Error: Missing essential files.")                            
            return                                                              
                                                                                
        print(f"--- Starting USB Serial Program (1Hz Mode) ---")                
        try:                                                                    
            self.pipeline = Gst.parse_launch(self.get_pipeline_string())        
            sink = self.pipeline.get_by_name("hailo_sink")                      
            sink.connect("new-sample", self.on_new_sample)                      
                                                                                
            self.pipeline.set_state(Gst.State.PLAYING)                          
            self.mainloop.run()                                                 
        except KeyboardInterrupt:                                               
            print("\nStopping...")                                              
        finally:                                                                
            if self.pipeline: self.pipeline.set_state(Gst.State.NULL)           
            if self.mm: self.mm.close()                                         
            if self.ser: self.ser.close()                                       
            print("Disconnected.")                                              
                                                                                
if __name__ == "__main__":                                                      
    app = VehicleDetectorIntegrated()                                           
    app.run()
