import subprocess
import time
import urllib.request
import os
import sys
import csv
import json
import asyncio
import aiohttp
import psutil

# Configurações
TOTAL_REQUESTS = 100000
MAX_CONCURRENT_REQUESTS = 1000
FATORIAL_NUM = 10

SERVERS = [
    {
        "name": "Node.js (Express)",
        "csv_name": "nodejs_results.csv",
        "cwd": "javascript",
        "command": ["node", "index.js"],
        "url": f"http://localhost:3000/{FATORIAL_NUM}"
    },
    {
        "name": "Bun (Express)",
        "csv_name": "bun_results.csv",
        "cwd": "javascript-bun",
        "command": ["bun", "index.js"],
        "url": f"http://localhost:3001/{FATORIAL_NUM}"
    },
    {
        "name": "Python (FastAPI)",
        "csv_name": "python_results.csv",
        "cwd": "python",
        "command": ["venv/bin/python", "main.py"],
        "url": f"http://localhost:8000/{FATORIAL_NUM}"
    },
    {
        "name": "Rust (Actix)",
        "csv_name": "rust_results.csv",
        "cwd": "rust",
        "build_command": ["cargo", "build", "--release"],
        "command": ["./target/release/rust"],
        "url": f"http://localhost:8080/{FATORIAL_NUM}"
    }
]

def wait_for_server(url, retries=30, delay=0.5):
    """Aguarda o servidor responder na URL especificada."""
    for _ in range(retries):
        try:
            with urllib.request.urlopen(url) as response:
                if response.status == 200:
                    return True
        except:
            time.sleep(delay)
    return False

async def fetch(session, url, index, semaphore):
    async with semaphore:
        start_time = time.perf_counter()
        try:
            async with session.get(url) as response:
                status_code = response.status
                content = await response.text()
                result_val = ""
                
                try:
                    json_data = json.loads(content)
                    result_val = json_data.get("result", content)
                except:
                    result_val = content
                
                end_time = time.perf_counter()
                duration = end_time - start_time
                    
                return {
                    "index": index,
                    "statusCode": status_code,
                    "result": result_val,
                    "error": None,
                    "duration": duration
                }
        except Exception as e:
            end_time = time.perf_counter()
            duration = end_time - start_time
            return {
                "index": index,
                "statusCode": "ERROR",
                "result": "",
                "error": str(e),
                "duration": duration
            }

async def monitor_memory(pid, stop_event):
    """Monitora o uso de memória (RSS) de um processo até o evento de parada."""
    process = psutil.Process(pid)
    max_mem = 0
    try:
        while not stop_event.is_set():
            # Obtém memória RSS em bytes e converte para MB
            mem = process.memory_info().rss / (1024 * 1024)
            if mem > max_mem:
                max_mem = mem
            await asyncio.sleep(0.1)
    except psutil.NoSuchProcess:
        pass
    return max_mem

async def run_benchmark_async(server_info):
    """Executa o benchmark assíncrono para um servidor."""
    url = server_info["url"]
    name = server_info["name"]
    csv_file = server_info["csv_name"]
    pid = server_info["pid"]
    
    print(f"\nTestando {name}...")
    
    semaphore = asyncio.Semaphore(MAX_CONCURRENT_REQUESTS)
    
    # Iniciar monitoramento de memória em background
    stop_memory_monitor = asyncio.Event()
    memory_task = asyncio.create_task(monitor_memory(pid, stop_memory_monitor))
    
    start = time.time()
    
    # Configurar conector para permitir a concorrência desejada
    # O padrão do aiohttp é 100, o que limita o teste real
    connector = aiohttp.TCPConnector(limit=MAX_CONCURRENT_REQUESTS)
    
    async with aiohttp.ClientSession(connector=connector) as session:
        tasks = []
        for i in range(1, TOTAL_REQUESTS + 1):
            tasks.append(fetch(session, url, i, semaphore))
        
        results = await asyncio.gather(*tasks)
    
    duration = time.time() - start
    
    # Parar monitoramento de memória e obter resultado
    stop_memory_monitor.set()
    max_memory_mb = await memory_task
    
    # Processar resultados
    success = 0
    errors = 0
    durations = []
    
    with open(csv_file, mode='w', newline='') as file:
        writer = csv.writer(file)
        writer.writerow(["index", "statusCode", "result", "responseTime"])
        
        for res in results:
            writer.writerow([res["index"], res["statusCode"], res["result"], f"{res['duration']:.6f}"])
            if res["statusCode"] == 200:
                success += 1
            else:
                errors += 1
            durations.append(res['duration'])
    
    avg_time = duration / TOTAL_REQUESTS if TOTAL_REQUESTS else 0
    rps = TOTAL_REQUESTS / duration if duration > 0 else 0
    
    min_time = min(durations) if durations else 0
    max_time = max(durations) if durations else 0
    avg_latency = sum(durations) / len(durations) if durations else 0
    
    print(f"  CSV Salvo:   {csv_file}")
    
    return {
        "name": name,
        "total_time": duration,
        "avg_time": avg_time,
        "rps": rps,
        "success": success,
        "errors": errors,
        "max_memory_mb": max_memory_mb,
        "min_time": min_time,
        "max_time": max_time,
        "avg_latency": avg_latency
    }

def main():
    root_dir = os.getcwd()
    processes = []
    
    print("Iniciando servidores...")
    
    # Etapa de Build
    for srv in SERVERS:
        if "build_command" in srv:
            print(f"Compilando {srv['name']}... (Isso pode demorar)")
            cwd = os.path.join(root_dir, srv['cwd'])
            try:
                subprocess.run(srv['build_command'], cwd=cwd, check=True)
            except subprocess.CalledProcessError as e:
                print(f"Erro ao compilar {srv['name']}: {e}")
                return

    try:
        for srv in SERVERS:
            # print(f"Subindo {srv['name']}...")
            cwd = os.path.join(root_dir, srv['cwd'])
            
            # Iniciar processo em background
            proc = subprocess.Popen(
                srv['command'], 
                cwd=cwd, 
                stdout=subprocess.DEVNULL, 
                stderr=subprocess.DEVNULL
            )
            processes.append(proc)
            srv['pid'] = proc.pid # Armazenar PID para monitoramento
            
            # Esperar servidor ficar online
            if wait_for_server(srv['url']):
                print(f"{srv['name']} está online!")
            else:
                print(f"ALERTA: Falha ao conectar em {srv['name']} após várias tentativas.")
        
        print("\n" + "="*40)
        print(f"INICIANDO BENCHMARK ({TOTAL_REQUESTS} requests/servidor)")
        print(f"CONCORRÊNCIA MÁXIMA: {MAX_CONCURRENT_REQUESTS}")
        print("="*40)
        
        # Pausa extra para garantir estabilidade
        time.sleep(2)
        
        results = []
        for srv in SERVERS:
            # Executar o loop assíncrono para cada servidor
            res = asyncio.run(run_benchmark_async(srv))
            results.append(res)
            
        # Exibir Tabela Final
        print("\n" + "="*160)
        print(f"{'Linguagem':<20} | {'Tempo Total (s)':<15} | {'Req/Sec':<12} | {'Média (s)':<12} | {'Mínimo (s)':<12} | {'Máximo (s)':<12} | {'Sucesso':<8} | {'Erro':<8} | {'Memória Max (MB)':<16}")
        print("-" * 160)
        for r in results:
            print(f"{r['name']:<20} | {r['total_time']:<15.4f} | {r['rps']:<12.2f} | {r['avg_latency']:<12.4f} | {r['min_time']:<12.4f} | {r['max_time']:<12.4f} | {r['success']:<8} | {r['errors']:<8} | {r['max_memory_mb']:<16.2f}")
        print("="*160)
            
    except KeyboardInterrupt:
        print("\nInterrompido pelo usuário.")
    except Exception as e:
        print(f"\nErro inesperado: {e}")
    finally:
        print("\nParando servidores...")
        for proc in processes:
            try:
                proc.terminate()
                proc.wait(timeout=2)
            except:
                proc.kill()
        print("Servidores parados.")

if __name__ == "__main__":
    main()
