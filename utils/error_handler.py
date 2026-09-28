"""
Error Handler Utility
Provides multi-language error messages and solutions
"""

import streamlit as st
import traceback


def display_training_error(error, lang="th"):
    """
    Display training error with helpful messages in multiple languages
    
    Args:
        error: Exception object
        lang: Language code ('th', 'en', 'zh')
    """
    error_msg = str(error)
    
    # Missing values (NaN)
    if "NaN" in error_msg or "missing values" in error_msg:
        error_title = {
            "th": "❌ **ข้อมูลมีค่า Missing (NaN)**",
            "en": "❌ **Data contains Missing Values (NaN)**",
            "zh": "❌ **数据包含缺失值 (NaN)**"
        }
        st.error(error_title.get(lang, error_title["th"]))
        
        error_solution = {
            "th": """
**วิธีแก้ไข:**
1. ตรวจสอบและลบ/แทนที่ค่า missing ในข้อมูลก่อนอัพโหลด
2. ใช้ pandas: `df.fillna()` หรือ `df.dropna()`
3. หรือใช้ models ที่รองรับ NaN เช่น:
   - HistGradientBoosting
   - LightGBM
   - CatBoost

**ตัวอย่างโค้ด:**
```python
# แทนที่ด้วยค่าเฉลี่ย
df.fillna(df.mean(), inplace=True)

# หรือลบแถวที่มี missing
df.dropna(inplace=True)
```
""",
            "en": """
**Solution:**
1. Check and remove/replace missing values before uploading
2. Use pandas: `df.fillna()` or `df.dropna()`
3. Or use models that support NaN:
   - HistGradientBoosting
   - LightGBM
   - CatBoost

**Example Code:**
```python
# Fill with mean
df.fillna(df.mean(), inplace=True)

# Or drop rows with missing values
df.dropna(inplace=True)
```
""",
            "zh": """
**解决方案:**
1. 上传前检查并删除/替换缺失值
2. 使用 pandas: `df.fillna()` 或 `df.dropna()`
3. 或使用支持 NaN 的模型:
   - HistGradientBoosting
   - LightGBM
   - CatBoost

**示例代码:**
```python
# 用平均值填充
df.fillna(df.mean(), inplace=True)

# 或删除有缺失值的行
df.dropna(inplace=True)
```
"""
        }
        st.markdown(error_solution.get(lang, error_solution["th"]))
    
    # Wrong Problem Type
    elif "Invalid classes" in error_msg or "Expected:" in error_msg:
        error_title = {
            "th": "❌ **เลือก Problem Type ผิด**",
            "en": "❌ **Wrong Problem Type Selected**",
            "zh": "❌ **选择了错误的问题类型**"
        }
        st.error(error_title.get(lang, error_title["th"]))
        
        error_solution = {
            "th": """
**ปัญหา:** คุณเลือก **Classification** แต่ Target column มีค่าเป็นตัวเลขต่อเนื่อง (Continuous)

**วิธีแก้ไข:**
1. เปลี่ยน Problem Type เป็น **Regression** ถ้า Target เป็นตัวเลขที่ต้องการทำนาย (เช่น ราคา, อุณหภูมิ)
2. หรือแปลง Target เป็น categories ถ้าต้องการทำ Classification

**ตัวอย่าง:**
- **Regression**: ทำนายราคา (18.31, 18.82, ...) ✅
- **Classification**: จำแนกประเภท (A, B, C หรือ 0, 1, 2) ✅
""",
            "en": """
**Problem:** You selected **Classification** but Target column contains continuous numeric values

**Solution:**
1. Change Problem Type to **Regression** if Target is a numeric value to predict (e.g., price, temperature)
2. Or convert Target to categories if you want Classification

**Examples:**
- **Regression**: Predict price (18.31, 18.82, ...) ✅
- **Classification**: Classify categories (A, B, C or 0, 1, 2) ✅
""",
            "zh": """
**问题:** 您选择了 **分类** 但目标列包含连续数值

**解决方案:**
1. 如果目标是要预测的数值（如价格、温度），请将问题类型更改为 **回归**
2. 或者如果要进行分类，请将目标转换为类别

**示例:**
- **回归**: 预测价格 (18.31, 18.82, ...) ✅
- **分类**: 分类类别 (A, B, C 或 0, 1, 2) ✅
"""
        }
        st.markdown(error_solution.get(lang, error_solution["th"]))
    
    # Invalid values
    elif "could not convert" in error_msg or "invalid literal" in error_msg:
        error_title = {
            "th": "❌ **ข้อมูลมีค่าที่ไม่ถูกต้อง**",
            "en": "❌ **Data contains invalid values**",
            "zh": "❌ **数据包含无效值**"
        }
        st.error(error_title.get(lang, error_title["th"]))
        
        error_solution = {
            "th": """
**ปัญหา:** มีค่าที่ไม่สามารถแปลงเป็นตัวเลขได้

**วิธีแก้ไข:**
1. ตรวจสอบว่า Feature columns เป็นตัวเลขหรือ categorical ที่ถูกต้อง
2. ลบหรือแปลงค่าที่ผิดปกติ
3. ตรวจสอบว่า Target column เหมาะสมกับ Problem Type
""",
            "en": """
**Problem:** Contains values that cannot be converted to numbers

**Solution:**
1. Check that Feature columns are valid numbers or categorical data
2. Remove or convert invalid values
3. Verify Target column is appropriate for Problem Type
""",
            "zh": """
**问题:** 包含无法转换为数字的值

**解决方案:**
1. 检查特征列是否为有效的数字或分类数据
2. 删除或转换无效值
3. 验证目标列是否适合问题类型
"""
        }
        st.markdown(error_solution.get(lang, error_solution["th"]))
    
    # Infinite values
    elif "infinite" in error_msg.lower() or "inf" in error_msg.lower():
        error_title = {
            "th": "❌ **ข้อมูลมีค่า Infinite**",
            "en": "❌ **Data contains Infinite values**",
            "zh": "❌ **数据包含无穷值**"
        }
        st.error(error_title.get(lang, error_title["th"]))
        
        error_solution = {
            "th": """
**วิธีแก้ไข:**
```python
# แทนที่ค่า infinite
df.replace([np.inf, -np.inf], np.nan, inplace=True)
df.fillna(df.mean(), inplace=True)
```
""",
            "en": """
**Solution:**
```python
# Replace infinite values
df.replace([np.inf, -np.inf], np.nan, inplace=True)
df.fillna(df.mean(), inplace=True)
```
""",
            "zh": """
**解决方案:**
```python
# 替换无穷值
df.replace([np.inf, -np.inf], np.nan, inplace=True)
df.fillna(df.mean(), inplace=True)
```
"""
        }
        st.markdown(error_solution.get(lang, error_solution["th"]))
    
    # Memory/Size errors
    elif "memory" in error_msg.lower() or "out of memory" in error_msg.lower():
        error_title = {
            "th": "❌ **หน่วยความจำไม่เพียงพอ**",
            "en": "❌ **Out of Memory**",
            "zh": "❌ **内存不足**"
        }
        st.error(error_title.get(lang, error_title["th"]))
        
        error_solution = {
            "th": """
**วิธีแก้ไข:**
1. ลดขนาดข้อมูล (ใช้ sample)
2. ลดจำนวน features
3. ใช้ model ที่ใช้หน่วยความจำน้อยกว่า
4. เพิ่ม RAM หรือใช้ cloud computing
""",
            "en": """
**Solution:**
1. Reduce data size (use sampling)
2. Reduce number of features
3. Use models that require less memory
4. Add more RAM or use cloud computing
""",
            "zh": """
**解决方案:**
1. 减少数据大小（使用采样）
2. 减少特征数量
3. 使用需要较少内存的模型
4. 增加 RAM 或使用云计算
"""
        }
        st.markdown(error_solution.get(lang, error_solution["th"]))
    
    # File/Image errors
    elif "cannot identify image" in error_msg.lower() or "image file" in error_msg.lower():
        error_title = {
            "th": "❌ **ไฟล์ภาพไม่ถูกต้อง**",
            "en": "❌ **Invalid Image File**",
            "zh": "❌ **无效的图像文件**"
        }
        st.error(error_title.get(lang, error_title["th"]))
        
        error_solution = {
            "th": """
**วิธีแก้ไข:**
1. ตรวจสอบว่าไฟล์เป็นรูปภาพที่ถูกต้อง (PNG, JPG, JPEG)
2. ตรวจสอบว่าไฟล์ไม่เสียหาย
3. ลองแปลงไฟล์เป็นรูปแบบอื่น
""",
            "en": """
**Solution:**
1. Verify file is a valid image (PNG, JPG, JPEG)
2. Check that file is not corrupted
3. Try converting file to another format
""",
            "zh": """
**解决方案:**
1. 验证文件是有效的图像（PNG、JPG、JPEG）
2. 检查文件是否损坏
3. 尝试将文件转换为其他格式
"""
        }
        st.markdown(error_solution.get(lang, error_solution["th"]))
    
    # General error
    else:
        error_title = {
            "th": f"❌ **เกิดข้อผิดพลาด:** {error_msg}",
            "en": f"❌ **Error occurred:** {error_msg}",
            "zh": f"❌ **发生错误:** {error_msg}"
        }
        st.error(error_title.get(lang, error_title["th"]))
        
        error_solution = {
            "th": """
**คำแนะนำทั่วไป:**
1. ตรวจสอบว่าข้อมูลสะอาดและพร้อมใช้งาน
2. ตรวจสอบว่าเลือก Features และ Target ถูกต้อง
3. ตรวจสอบว่า Problem Type เหมาะสมกับข้อมูล
4. ลองใช้ model อื่น
""",
            "en": """
**General Recommendations:**
1. Verify data is clean and ready to use
2. Check that Features and Target are correctly selected
3. Verify Problem Type matches your data
4. Try a different model
""",
            "zh": """
**一般建议:**
1. 验证数据是否干净且可用
2. 检查特征和目标是否正确选择
3. 验证问题类型是否与数据匹配
4. 尝试其他模型
"""
        }
        st.markdown(error_solution.get(lang, error_solution["th"]))
    
    # Show detailed error in expander
    expander_label = {
        "th": "🔍 ดูรายละเอียด Error",
        "en": "🔍 View Error Details",
        "zh": "🔍 查看错误详情"
    }
    with st.expander(expander_label.get(lang, expander_label["th"])):
        st.code(error_msg)
        st.code(traceback.format_exc())
