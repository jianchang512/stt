try:
    import torch
    from torch.backends import cudnn
except ModuleNotFoundError as exc:
    if exc.name != "torch":
        raise
    raise SystemExit("此可选的 CUDA 检查需要单独安装 PyTorch。CPU 识别无需此步骤。")

if torch.cuda.is_available():
    
    if cudnn.is_available() and cudnn.is_acceptable(torch.tensor(1.).cuda()):
        print('PyTorch 可以使用 CUDA 和 cuDNN。')
        print('STT 默认使用 CPU。如需启用 CUDA，请将 set.ini 中的 devtype=cpu 改为 devtype=cuda，保存后重启 STT。')
        print('如果实际使用时仍提示 CUDA 相关错误，请尝试升级显卡驱动。')
    else:
        print('cuda可用但cudnn不可用，cuda11.x请安装cudnn8,cuda12.x请安装cudnn9')
        
else:
    print("当前计算机CUDA不可用")
   
input("\n回车关闭")