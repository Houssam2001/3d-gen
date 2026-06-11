from pathlib import Path
import cv2
import numpy as np

class AIImageAnalyzer:
    def analyze_image(self, img_path, sat_path):
        """
        Analyze the similarity of img_path to the satellite image sat_path,
        determine its purpose, and rate its helpfulness.
        """
        try:
            # Load images
            img = cv2.imread(str(img_path))
            sat = cv2.imread(str(sat_path))
            
            if img is None or sat is None:
                return {
                    "image_path": str(img_path),
                    "image_name": Path(img_path).name,
                    "similarity_score": 0.0,
                    "purpose": "Other/Unclassified",
                    "helpfulness": 0.1,
                    "notes": "Failed to read image files."
                }
            
            # 1. Compute HSV histogram similarity
            hsv_img = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
            hsv_sat = cv2.cvtColor(sat, cv2.COLOR_BGR2HSV)
            
            # We calculate histogram on H & S channels
            hist_img = cv2.calcHist([hsv_img], [0, 1], None, [50, 60], [0, 180, 0, 256])
            hist_sat = cv2.calcHist([hsv_sat], [0, 1], None, [50, 60], [0, 180, 0, 256])
            
            cv2.normalize(hist_img, hist_img, 0, 1, cv2.NORM_MINMAX)
            cv2.normalize(hist_sat, hist_sat, 0, 1, cv2.NORM_MINMAX)
            
            # Correlation score ranges from -1 to 1 (we clamp to 0 to 1)
            hist_sim = max(0.0, float(cv2.compareHist(hist_img, hist_sat, cv2.HISTCMP_CORREL)))
            
            # 2. Compute edge density similarity
            gray_img = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
            gray_sat = cv2.cvtColor(sat, cv2.COLOR_BGR2GRAY)
            
            edges_img = cv2.Canny(gray_img, 50, 150)
            edges_sat = cv2.Canny(gray_sat, 50, 150)
            
            # Resize edges of img to match sat size for spatial correlation
            h, w = edges_sat.shape
            edges_img_resized = cv2.resize(edges_img, (w, h))
            
            edge_sim = float(np.mean(edges_img_resized == edges_sat))
            
            # Combined similarity score
            similarity = 0.7 * hist_sim + 0.3 * edge_sim
            
            # 3. Detect features to classify purpose
            is_map = self._check_is_map_diagram(gray_img, img)
            has_sky = self._detect_sky_region(img, hsv_img)
            
            if is_map:
                purpose = "Map/Diagram"
                helpfulness = 0.5
                notes = "High percentage of white background or uniform color bands indicating a schematic layout."
            elif has_sky:
                purpose = "Ground/Street-Level Photo"
                helpfulness = 0.7
                notes = "Detected sky or horizon region in the upper part of the image, indicating perspective view."
            elif hist_sim > 0.45:
                purpose = "Satellite/Aerial View"
                helpfulness = 0.95
                notes = "High color correlation and lack of sky indicating a top-down aerial or satellite perspective."
            else:
                purpose = "Other/Unclassified"
                helpfulness = 0.3
                notes = "General image of the site, likely oblique view or details."
                
            return {
                "image_path": str(img_path),
                "image_name": Path(img_path).name,
                "color_similarity": round(hist_sim, 4),
                "edge_similarity": round(edge_sim, 4),
                "similarity_score": round(similarity, 4),
                "purpose": purpose,
                "helpfulness": helpfulness,
                "has_sky": has_sky,
                "is_map": is_map,
                "notes": notes
            }
        except Exception as e:
            return {
                "image_path": str(img_path),
                "similarity_score": 0.0,
                "purpose": "Other/Unclassified",
                "helpfulness": 0.1,
                "notes": f"Error during analysis: {e}"
            }

    def _check_is_map_diagram(self, gray, bgr):
        """
        Check if the image is likely a map, schematic or diagram.
        Usually maps have very high average brightness and low standard deviation of color,
        with a large percentage of pixels close to pure white.
        """
        h, w = gray.shape
        total_pixels = h * w
        
        # Count white pixels (brightness > 240)
        white_pixels = np.sum(gray > 240)
        white_ratio = white_pixels / total_pixels
        
        # Color variance
        std_dev = np.std(bgr)
        
        return (white_ratio > 0.45) or (std_dev < 15.0)

    def _detect_sky_region(self, bgr, hsv):
        """
        Detect if the upper 30% of the image contains sky.
        Sky is characterized by high brightness (Value in HSV) and either:
        - High saturation in the blue hue range (100 to 140 in OpenCV hue space)
        - Very low saturation (gray/white sky) with high brightness.
        """
        h, w, _ = bgr.shape
        upper_h = int(h * 0.35)
        upper_region = hsv[:upper_h, :]
        
        total_upper_pixels = upper_h * w
        if total_upper_pixels == 0:
            return False
            
        H, S, V = cv2.split(upper_region)
        
        # Blue sky: Hue between 100 and 140, Saturation > 50, Value > 100
        blue_sky = (H >= 100) & (H <= 140) & (S > 50) & (V > 100)
        
        # Cloudy/Overcast sky: Saturation < 35, Value > 180
        cloudy_sky = (S < 35) & (V > 180)
        
        sky_pixels = np.sum(blue_sky | cloudy_sky)
        sky_ratio = sky_pixels / total_upper_pixels
        
        return sky_ratio > 0.20
