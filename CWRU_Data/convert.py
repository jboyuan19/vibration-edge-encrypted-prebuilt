# 先在终端执行: pip install scipy pandas
import scipy.io
import pandas as pd
import numpy as np

# 1. 填入你刚才下载的官方 .mat 文件名
mat_file = '105.mat'
csv_file = 'cwru_fault.csv'

try:
    # 2. 读取 MATLAB 文件
    mat_data = scipy.io.loadmat(mat_file)
    print("成功读取 .mat 文件，正在提取核心振动数据...")
    
    # 3. 暴力破解键名（官方数据的键名经常带随机编号，比如 X097_DE_time）
    de_key = [k for k in mat_data.keys() if 'DE_time' in k][0]
    fe_key = [k for k in mat_data.keys() if 'FE_time' in k]
    
    # 4. 提取数据
    de_data = mat_data[de_key].flatten()
    # 有些文件可能没有风扇端(FE)数据，做个冗余保护
    fe_data = mat_data[fe_key[0]].flatten() if fe_key else np.zeros_like(de_data)
    
    # 5. 组装成 Pandas 数据框
    df = pd.DataFrame({
        'DE_time': de_data,
        'FE_time': fe_data,
        'RPM': 1797  # 官方文档里正常工况通常是 1797 转
    })
    
    # 6. 导出为纯净的 CSV
    df.to_csv(csv_file, index=False)
    print(f"✅ 转换完美成功！纯净的工业数据已保存为: {csv_file}")
    
except Exception as e:
    print(f"❌ 转换失败，原因: {e}")