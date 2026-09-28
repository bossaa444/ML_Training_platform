# 📝 Sample Text Datasets

ชุดข้อมูลตัวอย่างสำหรับทดสอบ Text Classification Model

---

## 📁 ไฟล์ Dataset ที่มี

### 1. **sample_text_sentiment.csv** - วิเคราะห์ความรู้สึก (Sentiment Analysis)
- **จำนวนข้อมูล:** 100 rows
- **คอลัมน์:**
  - `text`: ข้อความรีวิวสินค้า/บริการ
  - `sentiment`: ความรู้สึก (positive, negative, neutral)
- **การกระจาย:** สมดุล (33-34 ต่อ class)
- **ภาษา:** ไทย
- **ตัวอย่าง:**
  ```
  "สินค้าดีมาก ส่งเร็ว บริการประทับใจ" → positive
  "ของไม่ดีเลย ส่งช้ามาก ผิดหวังมาก" → negative
  "ราคาพอใช้ คุณภาพปานกลาง" → neutral
  ```

**แนะนำ Model:** Naive Bayes, Logistic Regression
**Accuracy คาดหวัง:** 85-95%

---

### 2. **sample_text_news.csv** - จำแนกหมวดหมู่ข่าว (News Classification)
- **จำนวนข้อมูล:** 100 rows
- **คอลัมน์:**
  - `headline`: หัวข้อข่าว
  - `category`: หมวดหมู่ (sports, economy, politics, science)
- **การกระจาย:** สมดุล (25 ต่อ class)
- **ภาษา:** ไทย
- **ตัวอย่าง:**
  ```
  "ทีมชาติไทยชนะเวียดนาม 2-0 ในศึกฟุตบอลซีเกมส์" → sports
  "ราคาน้ำมันปรับขึ้น 50 สตางค์ต่อลิตร" → economy
  "รัฐบาลประกาศนโยบายช่วยเหลือเกษตรกร" → politics
  "นักวิทยาศาสตร์ค้นพบดาวเคราะห์ดวงใหม่" → science
  ```

**แนะนำ Model:** Logistic Regression, Random Forest
**Accuracy คาดหวัง:** 80-90%

---

### 3. **sample_text_spam.csv** - ตรวจจับ Spam (Spam Detection)
- **จำนวนข้อมูล:** 100 rows
- **คอลัมน์:**
  - `message`: ข้อความ
  - `label`: ประเภท (spam, ham)
- **การกระจาย:** สมดุล (50:50)
- **ภาษา:** ไทย
- **ตัวอย่าง:**
  ```
  "คุณชนะรางวัล 1 ล้านบาท คลิกเลย" → spam
  "ประชุมวันพรุ่งนี้ 10 โมง ห้องประชุม A" → ham
  ```

**แนะนำ Model:** Naive Bayes, SVM
**Accuracy คาดหวัง:** 90-98%

---

### 4. **sample_text_topic.csv** - จำแนกหัวข้อ (Topic Classification)
- **จำนวนข้อมูล:** 50 rows
- **คอลัมน์:**
  - `text`: ข้อความ
  - `topic`: หัวข้อ (technology, health, finance, entertainment, education)
- **การกระจาย:** สมดุล (10 ต่อ class)
- **ภาษา:** ไทย
- **ตัวอย่าง:**
  ```
  "Python เป็นภาษาโปรแกรมที่ใช้งานง่าย" → technology
  "การออกกำลังกายสม่ำเสมอช่วยให้สุขภาพแข็งแรง" → health
  ```

**แนะนำ Model:** Logistic Regression, Random Forest
**Accuracy คาดหวัง:** 75-85%

---

### 5. **sample_text_language.csv** - จำแนกภาษา (Language Detection)
- **จำนวนข้อมูล:** 30 rows
- **คอลัมน์:**
  - `text`: ข้อความ
  - `language`: ภาษา (thai, english, chinese)
- **การกระจาย:** สมดุล (10 ต่อ class)
- **ภาษา:** หลายภาษา
- **ตัวอย่าง:**
  ```
  "สวัสดีครับ ยินดีที่ได้รู้จัก" → thai
  "Hello how are you today" → english
  "你好 很高兴认识你" → chinese
  ```

**แนะนำ Model:** Naive Bayes, Logistic Regression
**Accuracy คาดหวัง:** 95-100%

---

## 🚀 วิธีใช้งาน

### 1. เปิดแอปพลิเคชัน
```bash
cd AI_TRAINING
streamlit run app.py
```

### 2. ตั้งค่าใน Sidebar
- เลือก **"ข้อความ (Text)"**
- เลือก **"Classification"**
- เลือก **"TF-IDF + Naive Bayes"** (แนะนำสำหรับเริ่มต้น)

### 3. อัปโหลด Dataset
- คลิก **"อัปโหลดไฟล์ CSV"**
- เลือกไฟล์ตัวอย่าง เช่น `sample_text_sentiment.csv`

### 4. เลือกคอลัมน์
- **Text Column:** เลือกคอลัมน์ที่มีข้อความ (text, headline, message)
- **Label Column:** เลือกคอลัมน์ที่มี label (sentiment, category, label, topic, language)

### 5. ฝึก Model
- กดปุ่ม **"🚀 เริ่มฝึก Model"**
- รอผลลัพธ์ (ประมาณ 5-30 วินาที)

### 6. ดูผลและทดสอบ
- ดู Accuracy, Confusion Matrix, Classification Report
- ทดสอบ model ด้วยข้อความใหม่
- ดาวน์โหลด model (.pkl) เพื่อนำไปใช้งาน

---

## 📊 ตารางเปรียบเทียบ Dataset

| Dataset | Rows | Classes | Balance | Difficulty | Best Model |
|---------|------|---------|---------|------------|------------|
| **Sentiment** | 100 | 3 | ✅ สมดุล | ⭐⭐ ง่าย | Naive Bayes |
| **News** | 100 | 4 | ✅ สมดุล | ⭐⭐⭐ ปานกลาง | Logistic Regression |
| **Spam** | 100 | 2 | ✅ สมดุล | ⭐ ง่ายมาก | Naive Bayes |
| **Topic** | 50 | 5 | ✅ สมดุล | ⭐⭐⭐⭐ ยาก | Random Forest |
| **Language** | 30 | 3 | ✅ สมดุล | ⭐ ง่ายมาก | Naive Bayes |

---

## 🎯 แนะนำการใช้งานตาม Use Case

### **เริ่มต้นเรียนรู้ Text Classification**
→ ใช้ **sample_text_spam.csv** (ง่ายที่สุด, Accuracy สูง)

### **ทดสอบ Sentiment Analysis**
→ ใช้ **sample_text_sentiment.csv** (3 classes, ข้อมูลเยอะ)

### **ทดสอบ Multi-class Classification**
→ ใช้ **sample_text_news.csv** (4 classes, ข้อมูลเยอะ)

### **ทดสอบกับข้อมูลน้อย**
→ ใช้ **sample_text_topic.csv** หรือ **sample_text_language.csv**

### **ทดสอบ Binary Classification**
→ ใช้ **sample_text_spam.csv** (2 classes: spam/ham)

---

## 💡 เคล็ดลับ

### **1. เริ่มต้นอย่างไร?**
```
✅ เริ่มจาก: sample_text_spam.csv
✅ Model: Naive Bayes
✅ Max Features: 5000
✅ Test Size: 20%
```

### **2. ถ้าต้องการทดสอบ Model ต่างๆ**
```
1. Naive Bayes (เร็วที่สุด)
2. Logistic Regression (สมดุล)
3. Random Forest (แม่นยำสูง)
4. SVM (ดีกับข้อมูลมิติสูง)
```

### **3. ถ้าต้องการปรับแต่ง**
```
🔧 เปิด Advanced Mode
🔧 ปรับ N-gram Range: (1,2)
🔧 ปรับ Max Features: 3000-10000
🔧 ปรับ Model Hyperparameters
```

### **4. ถ้า Accuracy ต่ำ**
```
⚠️ ตรวจสอบ:
   - ข้อมูลสมดุลหรือไม่?
   - ข้อมูลเพียงพอหรือไม่?
   - เลือก Model ที่เหมาะสมหรือไม่?

🔧 แก้ไข:
   - เปลี่ยน Model
   - เพิ่ม Max Features
   - ปรับ Hyperparameters
```

---

## 📚 ตัวอย่างผลลัพธ์ที่คาดหวัง

### **sample_text_sentiment.csv**
```
Model: Naive Bayes
Accuracy: 0.90-0.95
Precision: 0.88-0.93
Recall: 0.87-0.92
F1-Score: 0.88-0.92
```

### **sample_text_news.csv**
```
Model: Logistic Regression
Accuracy: 0.85-0.90
Precision: 0.83-0.88
Recall: 0.82-0.87
F1-Score: 0.83-0.88
```

### **sample_text_spam.csv**
```
Model: Naive Bayes
Accuracy: 0.95-0.98
Precision: 0.94-0.97
Recall: 0.93-0.96
F1-Score: 0.94-0.97
```

---

## 🔄 การสร้าง Dataset เอง

ถ้าต้องการสร้าง dataset เอง ให้ทำตามขั้นตอนนี้:

### **1. สร้างไฟล์ CSV**
```csv
text,label
"ข้อความที่ 1",class1
"ข้อความที่ 2",class2
"ข้อความที่ 3",class1
```

### **2. ข้อแนะนำ**
- ควรมีข้อมูลอย่างน้อย **100-200 ตัวอย่างต่อ class**
- ข้อมูลควร **สมดุล** (แต่ละ class มีจำนวนใกล้เคียงกัน)
- ข้อความควร **สะอาด** (ไม่มี HTML tags, special characters มากเกินไป)
- ควรมี **ความหลากหลาย** ในแต่ละ class

### **3. ตรวจสอบคุณภาพ**
```python
import pandas as pd

df = pd.read_csv('your_dataset.csv')

# ตรวจสอบจำนวนข้อมูล
print(f"Total rows: {len(df)}")

# ตรวจสอบการกระจาย
print(df['label'].value_counts())

# ตรวจสอบข้อมูลที่หายไป
print(df.isnull().sum())
```

---

## ❓ FAQ

**Q: Dataset ไหนเหมาะสำหรับเริ่มต้น?**
A: **sample_text_spam.csv** - ง่ายที่สุด, Accuracy สูง, เรียนรู้ได้เร็ว

**Q: ทำไม Accuracy ต่ำกว่าที่คาดหวัง?**
A: อาจเป็นเพราะ:
- ข้อมูลน้อยเกินไป (ควรมี 100+ ต่อ class)
- Model ไม่เหมาะสม (ลองเปลี่ยน model)
- Hyperparameters ไม่เหมาะสม (ลองปรับ)

**Q: สามารถใช้ dataset เหล่านี้ในโปรเจคจริงได้ไหม?**
A: ได้ แต่แนะนำให้เพิ่มข้อมูลให้มากขึ้น (500-1000+ rows) เพื่อความแม่นยำที่ดีขึ้น

**Q: รองรับภาษาอื่นนอกจากไทยไหม?**
A: ได้! TF-IDF + ML รองรับทุกภาษา (ดูตัวอย่างที่ sample_text_language.csv)

**Q: ต้องทำ text preprocessing ก่อนไหม?**
A: ไม่จำเป็น - TF-IDF จะจัดการให้อัตโนมัติ แต่ถ้าต้องการความแม่นยำสูงสุด ควร:
- ลบ HTML tags
- ลบ special characters ที่ไม่จำเป็น
- แปลงเป็นตัวพิมพ์เล็กทั้งหมด (สำหรับภาษาอังกฤษ)

---

## 📞 ต้องการความช่วยเหลือ?

- ดูคู่มือเพิ่มเติมที่ `TEXT_MODEL_GUIDE.md`
- ดูคู่มือทั่วไปที่ `README.md`
- ตรวจสอบ error ที่ `utils/error_handler.py`

---

**สร้างโดย:** AI Training Platform
**เวอร์ชัน:** 1.0
**อัปเดตล่าสุด:** มกราคม 2026

**Happy Training! 🚀**
