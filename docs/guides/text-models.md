# 📝 คู่มือการใช้งาน Text Model

## 🎯 ภาพรวม

Text Model ใช้สำหรับ **จำแนกหมวดหมู่ข้อความ** (Text Classification) เช่น:
- จำแนกความรู้สึก (Sentiment Analysis): บวก/ลบ/กลาง
- จำแนกหมวดหมู่ข่าว: กีฬา/การเมือง/เศรษฐกิจ
- จำแนก Spam/Ham
- จำแนกภาษา
- จำแนกหัวข้อ (Topic Classification)

---

## 📋 ขั้นตอนการใช้งาน

### 1️⃣ เตรียมข้อมูล

สร้างไฟล์ CSV ที่มี **2 คอลัมน์หลัก**:
- **คอลัมน์ข้อความ** (Text Column): ข้อความที่ต้องการจำแนก
- **คอลัมน์ Label** (Label Column): หมวดหมู่/ป้ายกำกับ

**ตัวอย่างไฟล์ CSV:**

```csv
text,label
"สินค้าดีมาก ส่งเร็ว บริการดี",positive
"ของไม่ดี ส่งช้า ผิดหวัง",negative
"ราคาพอใช้ คุณภาพปานกลาง",neutral
"แนะนำเลยครับ ประทับใจมาก",positive
"ไม่แนะนำ เสียเงินเปล่า",negative
```

**ข้อแนะนำ:**
- ควรมีข้อมูลอย่างน้อย **100-200 ตัวอย่างต่อ class**
- ข้อมูลควร **สมดุล** (แต่ละ class มีจำนวนใกล้เคียงกัน)
- ข้อความควร **สะอาด** (ไม่มี HTML tags, special characters มากเกินไป)

---

### 2️⃣ เปิดแอปพลิเคชัน

```bash
cd AI_TRAINING
streamlit run app.py
```

---

### 3️⃣ ตั้งค่าใน Sidebar

#### **เลือกประเภทข้อมูล:**
- เลือก **"ข้อความ (Text)"** หรือ **"Text Data"**

#### **เลือก Problem Type:**
- เลือก **"Classification (จำแนกประเภท)"**

#### **เลือกวิธีการ Classification:**

| วิธีการ | ความเร็ว | ความแม่นยำ | ความซับซ้อน | แนะนำสำหรับ |
|---------|----------|------------|-------------|-------------|
| **TF-IDF + ML** | ⚡⚡⚡ เร็วมาก | ⭐⭐⭐ ดี | ⭐⭐ ง่าย | **เริ่มต้น**, ข้อมูลขนาดเล็ก-กลาง |
| **BERT** | ⚡ ช้า | ⭐⭐⭐⭐⭐ ดีมาก | ⭐⭐⭐⭐ ยาก | ต้องการความแม่นยำสูง (ต้องมี GPU) |
| **GPT** | ⚡⚡ ปานกลาง | ⭐⭐⭐⭐ ดีมาก | ⭐⭐⭐⭐⭐ ยากมาก | งานสร้างสรรค์ (มีค่าใช้จ่าย) |

**แนะนำ:** เริ่มต้นด้วย **TF-IDF + ML** ก่อนเสมอ!

---

### 4️⃣ ตั้งค่า TF-IDF + ML (แนะนำ)

#### **การตั้งค่าพื้นฐาน:**

1. **Max Features** (1000-5000)
   - จำนวนคำสูงสุดที่จะใช้วิเคราะห์
   - **แนะนำ: 5000** สำหรับข้อมูลทั่วไป

2. **เลือก ML Model:**
   - **Naive Bayes** ⚡ เร็วที่สุด, เหมาะกับข้อความ (แนะนำสำหรับเริ่มต้น)
   - **Logistic Regression** ⚡⚡ เร็ว, แม่นยำดี
   - **Random Forest** ⚡ ช้ากว่า, แม่นยำสูง
   - **SVM** ⚡ ช้า, ดีกับข้อมูลมิติสูง

#### **Advanced Mode (ขั้นสูง):**

เปิด **Advanced Mode** เพื่อปรับแต่งเพิ่มเติม:

**TF-IDF Settings:**
- **N-gram Range:**
  - `(1,1)` - คำเดี่ยว (เร็ว)
  - `(1,2)` - คำเดี่ยว + คู่คำ (แนะนำ) ✅
  - `(1,3)` - รวมถึง 3 คำติดกัน (ละเอียด)

- **Min Document Frequency:** คำต้องปรากฏอย่างน้อย N documents (แนะนำ: 1-2)
- **Max Document Frequency:** คำต้องปรากฏไม่เกิน N% (แนะนำ: 90-100%)
- **Use IDF:** ใช้ Inverse Document Frequency (แนะนำ: เปิด) ✅
- **Sublinear TF:** ใช้ log scaling (แนะนำ: ปิด)

**Model Hyperparameters:**

**สำหรับ Logistic Regression:**
- **C (Regularization):** 0.1-10 (แนะนำ: 1.0)
- **Solver:** lbfgs (แนะนำ)
- **Max Iterations:** 1000-5000 (แนะนำ: 1000)

**สำหรับ Random Forest:**
- **Number of Trees:** 50-200 (แนะนำ: 100)
- **Max Depth:** 10-30 (แนะนำ: 20)
- **Min Samples Split:** 2-10 (แนะนำ: 2)

**สำหรับ SVM:**
- **C:** 0.1-10 (แนะนำ: 1.0)
- **Kernel:** rbf (แนะนำ)
- **Gamma:** scale (แนะนำ)

**สำหรับ Naive Bayes:**
- **Alpha (Smoothing):** 0.1-2.0 (แนะนำ: 1.0)

---

### 5️⃣ อัปโหลดข้อมูลและฝึก Model

1. **อัปโหลดไฟล์ CSV** ในหน้าหลัก
2. **เลือกคอลัมน์:**
   - เลือก **Text Column** (คอลัมน์ที่มีข้อความ)
   - เลือก **Label Column** (คอลัมน์ที่มี label/หมวดหมู่)

3. **ตรวจสอบสถิติข้อมูล:**
   - จำนวนข้อมูลทั้งหมด
   - จำนวน Classes
   - การกระจายของ Classes (ควรสมดุล)

4. **ตั้งค่าการฝึก:**
   - **Test Size:** 20-30% (แนะนำ: 20%)

5. **กดปุ่ม "🚀 เริ่มฝึก Model"**

---

## 📊 การอ่านผลลัพธ์

### **Metrics หลัก:**

1. **Accuracy (ความแม่นยำ)**
   - สัดส่วนของข้อความที่จำแนกถูกต้อง
   - **ค่าที่ดี:**
     - 0.90-1.00 = ดีมาก ⭐⭐⭐⭐⭐
     - 0.80-0.89 = ดี ⭐⭐⭐⭐
     - 0.70-0.79 = พอใช้ ⭐⭐⭐
     - < 0.70 = ควรปรับปรุง ⚠️

2. **Precision (ความแม่นยำของการทำนาย)**
   - จากที่ทำนายเป็น class นี้ มีกี่เปอร์เซ็นต์ที่ถูกต้อง
   - สูง = ทำนายแล้วมั่นใจได้

3. **Recall (ความครอบคลุม)**
   - จาก class นี้ทั้งหมด จับได้กี่เปอร์เซ็นต์
   - สูง = จับได้ครบถ้วน

4. **F1-Score**
   - ค่าเฉลี่ยฮาร์มอนิกของ Precision และ Recall
   - ค่าที่สมดุลที่สุด

### **Confusion Matrix:**
- แสดงการทำนายที่ถูก/ผิด
- แนวทแยง = ทำนายถูก ✅
- นอกแนวทแยง = ทำนายผิด ❌

### **Per-Class Metrics:**
- แสดง Precision, Recall, F1-Score แยกตาม class
- ช่วยดูว่า class ไหนทำนายได้ดี/ไม่ดี

---

## 💾 ดาวน์โหลดและใช้งาน Model

### **ดาวน์โหลด Model:**
1. หลังจากฝึกเสร็จ จะมีปุ่ม **"ดาวน์โหลด Model (.pkl)"**
2. กดดาวน์โหลด จะได้ไฟล์ `.pkl` ที่มี:
   - Trained model
   - TF-IDF vectorizer
   - Classes

### **ใช้งาน Model ใน Python:**

```python
import pickle
import pandas as pd

# โหลด model
with open('text_classifier_Naive_Bayes.pkl', 'rb') as f:
    model_data = pickle.load(f)

model = model_data['model']
vectorizer = model_data['vectorizer']
classes = model_data['classes']

# ทำนายข้อความใหม่
new_text = ["สินค้าดีมาก แนะนำเลย"]
text_tfidf = vectorizer.transform(new_text)
prediction = model.predict(text_tfidf)
probability = model.predict_proba(text_tfidf)

print(f"Prediction: {prediction[0]}")
print(f"Probability: {probability[0]}")
```

---

## 🔮 ทดสอบ Model

หลังจากฝึกเสร็จ สามารถทดสอบ model ได้ทันที:

1. ในส่วน **"🔮 ทดสอบ Model"**
2. พิมพ์ข้อความที่ต้องการทดสอบ
3. กดปุ่ม **"ทำนาย"**
4. ดูผลการทำนายและความมั่นใจ (Confidence)

---

## 🎯 เคล็ดลับการใช้งาน

### **1. เริ่มต้นอย่างไร?**
```
✅ เริ่มด้วย: TF-IDF + Naive Bayes
✅ Max Features: 5000
✅ Test Size: 20%
✅ ไม่ต้องเปิด Advanced Mode ก่อน
```

### **2. ถ้า Accuracy ต่ำ (<0.70)?**
```
🔧 ลองเปลี่ยน Model:
   - Naive Bayes → Logistic Regression
   - Logistic Regression → Random Forest

🔧 เพิ่ม Max Features: 5000 → 10000

🔧 เปิด Advanced Mode:
   - เปลี่ยน N-gram เป็น (1,2) หรือ (1,3)
   - ปรับ Min/Max Document Frequency

🔧 ตรวจสอบข้อมูล:
   - มีข้อมูลเพียงพอหรือไม่? (อย่างน้อย 100-200 ต่อ class)
   - ข้อมูลสมดุลหรือไม่?
   - ข้อความสะอาดหรือไม่?
```

### **3. Model ทำนาย class บางตัวไม่ดี?**
```
🔍 ดูที่ Confusion Matrix:
   - class ไหนที่สับสนกัน?
   - เพิ่มข้อมูลของ class ที่ทำนายไม่ดี

🔍 ดูที่ Per-Class Metrics:
   - Recall ต่ำ = จับไม่ครบ → เพิ่มข้อมูล
   - Precision ต่ำ = ทำนายผิดบ่อย → ปรับ features
```

### **4. ต้องการความแม่นยำสูงสุด?**
```
🚀 ลองใช้ Random Forest หรือ SVM
🚀 เพิ่ม Max Features เป็น 10000
🚀 เปิด Advanced Mode และปรับ hyperparameters
🚀 เพิ่มข้อมูลการฝึก
🚀 ถ้ามี GPU ลองใช้ BERT (กำลังพัฒนา)
```

### **5. ต้องการความเร็ว?**
```
⚡ ใช้ Naive Bayes
⚡ ลด Max Features เป็น 1000-3000
⚡ ใช้ N-gram (1,1) เท่านั้น
⚡ ลด Test Size เป็น 10-15%
```

---

## 📚 ตัวอย่างการใช้งาน

### **ตัวอย่าง 1: Sentiment Analysis (วิเคราะห์ความรู้สึก)**

**ข้อมูล:**
```csv
review,sentiment
"สินค้าดีมาก ประทับใจ",positive
"ของไม่ดี ผิดหวัง",negative
"ราคาพอใช้",neutral
```

**การตั้งค่า:**
- Method: TF-IDF + Naive Bayes
- Max Features: 5000
- Test Size: 20%

**ผลลัพธ์ที่คาดหวัง:** Accuracy > 0.85

---

### **ตัวอย่าง 2: News Classification (จำแนกข่าว)**

**ข้อมูล:**
```csv
headline,category
"ทีมชาติไทยชนะ 2-0",sports
"ราคาน้ำมันขึ้น",economy
"รัฐบาลประกาศนโยบายใหม่",politics
```

**การตั้งค่า:**
- Method: TF-IDF + Logistic Regression
- Max Features: 5000
- N-gram: (1,2)
- Test Size: 20%

**ผลลัพธ์ที่คาดหวัง:** Accuracy > 0.80

---

### **ตัวอย่าง 3: Spam Detection**

**ข้อมูล:**
```csv
message,label
"คุณชนะรางวัล 1 ล้านบาท คลิกเลย",spam
"ประชุมวันพรุ่งนี้ 10 โมง",ham
"ฟรี! ดาวน์โหลดเลย",spam
```

**การตั้งค่า:**
- Method: TF-IDF + SVM
- Max Features: 3000
- Kernel: rbf
- Test Size: 20%

**ผลลัพธ์ที่คาดหวัง:** Accuracy > 0.90

---

## ⚙️ การตั้งค่า Default ใน YAML

สามารถตั้งค่า default parameters ได้ที่:
**Config Tab → Text Tab**

หรือแก้ไขไฟล์: `config/models_config.yaml`

```yaml
text:
  default:
    test_size: 0.2
    max_features: 5000
  
  tfidf:
    ngram_range: [1, 2]
    min_df: 1
    max_df: 1.0
    use_idf: true
    sublinear_tf: false
  
  models:
    logistic_regression:
      max_iter: 1000
      C: 1.0
    
    naive_bayes:
      alpha: 1.0
```

---

## ❓ FAQ

**Q: รองรับภาษาไทยไหม?**
A: ใช่! TF-IDF + ML รองรับภาษาไทยได้ดี

**Q: ต้องมี GPU ไหม?**
A: TF-IDF + ML ไม่ต้องการ GPU (ใช้ CPU ได้)
   BERT ต้องการ GPU (กำลังพัฒนา)

**Q: ข้อมูลต้องมีกี่ตัวอย่าง?**
A: อย่างน้อย 100-200 ตัวอย่างต่อ class

**Q: Model ไหนดีที่สุด?**
A: ขึ้นอยู่กับข้อมูล แนะนำเริ่มจาก Naive Bayes → Logistic Regression → Random Forest

**Q: Accuracy ต่ำกว่า 0.70 ทำไง?**
A: 1) เพิ่มข้อมูล 2) เปลี่ยน model 3) ปรับ hyperparameters 4) ตรวจสอบคุณภาพข้อมูล

**Q: สามารถ retrain model ได้ไหม?**
A: ยังไม่ได้ - Text Model (TF-IDF + ML) เป็น traditional ML ต้องฝึกใหม่ทั้งหมด

**Q: BERT และ GPT ใช้ได้แล้วหรือยัง?**
A: ยังอยู่ในช่วงพัฒนา แนะนำใช้ TF-IDF + ML ก่อน

---

## 🚀 สรุป Quick Start

```
1. เตรียมไฟล์ CSV (text, label)
2. เปิดแอป: streamlit run app.py
3. เลือก: Text Data → Classification
4. เลือก: TF-IDF + Naive Bayes
5. อัปโหลด CSV
6. เลือก Text Column และ Label Column
7. กดปุ่ม "เริ่มฝึก Model"
8. ดูผลลัพธ์และดาวน์โหลด model
9. ทดสอบ model ด้วยข้อความใหม่
```

**เริ่มต้นง่ายๆ ใน 5 นาที!** 🎉

---

## 📞 ต้องการความช่วยเหลือ?

- ดูคู่มือเพิ่มเติมที่ `README.md`
- ตรวจสอบ error ที่ `utils/error_handler.py`
- ดูตัวอย่างข้อมูลที่ `sample_data.csv`

---

**สร้างโดย:** AI Training Platform
**เวอร์ชัน:** 1.0
**อัปเดตล่าสุด:** มกราคม 2026
