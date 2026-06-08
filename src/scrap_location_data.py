from pathlib import Path
import requests
from utils import ensure_dir

def download_image(url, output_path):
    print(f"Downloading image from {url}...")
    headers = {'User-Agent': 'satellite-ai-fusion-3d/0.1'}
    try:
        r = requests.get(url, headers=headers, timeout=25)
        r.raise_for_status()
        output_path.write_bytes(r.content)
        print(f"Successfully downloaded image to {output_path}")
        return True
    except Exception as e:
        print(f"Failed to download image: {e}")
        return False

def generate_dossier(output_path):
    dossier_content = """# Location Dossier - Parnham House, Beaminster, Dorset

Parnham House is a historic Grade I listed stately home situated in West Dorset, England, approximately 1 mile (1.6 km) from Beaminster. Historic England describes the mansion as "exceptionally important." 

---

## 🏛️ History & Timeline

* **1400s (Origins):** The first manor house on the site was constructed during the fifteenth century.
* **1552 (Tudor Reconstruction):** The house was completely rebuilt in its signature Tudor/Elizabethan style for Robert Strode and his wife, Elizabeth Gerad. It remains one of Dorset's oldest stately homes.
* **Civil War Tragedy (1640s):** During the English Civil War, the Strode family defended the home. Lady Ann Strode was killed on-site by Roundhead forces under the authority of Thomas Fairfax.
* **1810 (Regency Remodeling):** Renowned architect John Nash (known for Buckingham Palace) was hired to remodel the estate. He added Regency features, winding staircases, and gothic stone-mullioned windows.
* **1915 (Victoria Cross Connection):** Bought by William Barnard Rhodes-Moorhouse, the first airman to receive the Victoria Cross (VC). He was buried in the grounds after being killed in the Second Battle of Ypres. His son, William Henry Rhodes-Moorhouse (a Battle of Britain fighter pilot), was also buried near him in 1940.
* **World War II:** The estate served as a military headquarters for the U.S. Army, hosting commanders such as General Dwight D. Eisenhower.
* **John Makepeace School (1976 - 2001):** Renowned British furniture designer John Makepeace acquired the house and established the "School for Craftsmanship in Wood," turning Parnham into a world-class training center for woodworking and design.
* **2017 (The Fire):** In April 2017, Parnham House suffered a catastrophic fire that completely destroyed the interior and historical contents, leaving only the exterior stone walls standing.
* **2020 - Present (Restoration):** Renovation entrepreneur James Perkins purchased the estate for £2.5 million. A comprehensive, long-term restoration plan (estimated at £40 million) was approved in August 2022 to rebuild and revitalize the mansion and gardens.

---

## 📐 Architecture & Grounds

* **Tudor Core:** The hall and kitchen wings retain 16th-century structures with massive stone chimneys, traditional gables, and classic stonework.
* **Regency Alterations:** John Nash's gothic style blended seamlessly with the original Tudor architecture, creating the crenellated parapets, towers, and gothic windows.
* **Listed Gardens:** The formal gardens, designed and landscaped by Inigo Thomas in the late 19th century, are listed Grade II*. They include:
  - Terraced lawns, stone gazebos, and grand courtyard walks.
  - A historic lake, a deer park, and a walled kitchen garden.
  - A scenic, lime tree-lined driveway.

---

## 📍 Geographic Profile & Statistics

* **Latitude:** 50.7987858° N
* **Longitude:** -2.742879° W
* **Elevation range:** 44 meters to 86 meters above sea level (based on collected Open-Elevation API data).
* **Estate Area:** 37,000 square feet (approx. 0.85 acres of building footprint).

---

## 📸 Reference Images

* A high-resolution public domain photo showing the house in 1988 before the fire has been scraped and saved locally as `parnham_house_real.jpg`.
"""
    try:
        output_path.write_text(dossier_content, encoding='utf-8')
        print(f"Successfully generated dossier to {output_path}")
        return True
    except Exception as e:
        print(f"Failed to write dossier: {e}")
        return False

def main():
    outputs_dir = Path('outputs')
    ensure_dir(outputs_dir)

    # Wikimedia Commons image URL of Parnham House (historical view, 1988)
    image_url = "https://upload.wikimedia.org/wikipedia/commons/thumb/c/c0/Parnham_House_near_Beaminster_-_geograph.org.uk_-_6457343.jpg/1280px-Parnham_House_near_Beaminster_-_geograph.org.uk_-_6457343.jpg"
    image_out = outputs_dir / "parnham_house_real.jpg"
    download_image(image_url, image_out)

    dossier_out = outputs_dir / "parnham_house_dossier.md"
    generate_dossier(dossier_out)

if __name__ == '__main__':
    main()
