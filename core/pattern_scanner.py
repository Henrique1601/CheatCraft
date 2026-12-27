import ctypes
import re
from typing import List, Optional, Tuple
import pymem
import pymem.pattern
import pymem.process
import pymem.ressources.kernel32
import pymem.ressources.structure

MEM_COMMIT = 0x1000
PAGE_NOACCESS = 0x01
PAGE_READONLY = 0x02
PAGE_READWRITE = 0x04
PAGE_EXECUTE_READ = 0x20
PAGE_EXECUTE_READWRITE = 0x40
PAGE_EXECUTE_WRITECOPY = 0x80
PAGE_GUARD = 0x100


class PatternScanner:
    """
    Motor de varredura por assinaturas AOB (Array of Bytes com wildcards '??' ou '?').
    Encontra enderecos de funcoes e variaveis mesmo apos o jogo receber updates e patches.
    """

    @staticmethod
    def _tokenize(aob_str: str) -> List[str]:
        if not isinstance(aob_str, str) or not aob_str.strip():
            raise ValueError("AOB pattern string cannot be empty.")

        tokens = aob_str.strip().split()
        for t in tokens:
            if t not in ("?", "??"):
                clean = t[2:] if t.lower().startswith("0x") else t
                if not re.fullmatch(r"[0-9a-fA-F]{1,2}", clean):
                    raise ValueError(f"Invalid AOB byte token: '{t}'")
        return tokens

    @classmethod
    def parse_aob_string(cls, aob_str: str) -> Tuple[bytes, str]:
        """
        Converte string AOB estilo Cheat Engine (ex: '48 89 5C 24 ?? 57 48 83 EC 20')
        em uma tupla (bytes_pattern, mask).
        """
        tokens = cls._tokenize(aob_str)
        pattern_bytes = bytearray()
        mask_chars = []

        for t in tokens:
            if t in ("?", "??"):
                pattern_bytes.append(0)
                mask_chars.append("?")
            else:
                clean = t[2:] if t.lower().startswith("0x") else t
                pattern_bytes.append(int(clean, 16))
                mask_chars.append("x")

        return bytes(pattern_bytes), "".join(mask_chars)

    @classmethod
    def aob_to_regex(cls, aob_str: str) -> bytes:
        """
        Converte string AOB com wildcards ('?' ou '??') em regex bytes compativel com
        pymem.pattern.pattern_scan_module (b'.' para wildcards, re.escape para literais).
        """
        tokens = cls._tokenize(aob_str)
        parts: List[bytes] = []
        for t in tokens:
            if t in ("?", "??"):
                parts.append(b".")
            else:
                clean = t[2:] if t.lower().startswith("0x") else t
                val = int(clean, 16)
                parts.append(re.escape(bytes([val])))
        return b"".join(parts)

    @classmethod
    def find_in_buffer(
        cls,
        buffer: bytes,
        aob_str: str,
        base_address: int = 0,
        max_results: int = 1,
    ) -> List[int]:
        """Procura uma assinatura AOB (com wildcards) dentro de um buffer de bytes."""
        if not buffer or max_results <= 0:
            return []
        compiled = re.compile(cls.aob_to_regex(aob_str), re.DOTALL)
        matches: List[int] = []
        for m in compiled.finditer(buffer):
            matches.append(base_address + m.start())
            if len(matches) >= max_results:
                break
        return matches

    @classmethod
    def scan_module_aob(cls, pm: pymem.Pymem, module_name: str, aob_str: str) -> Optional[int]:
        """
        Varre o modulo especificado procurando a assinatura AOB com wildcards reais.
        Retorna o endereco de memoria absoluto do primeiro match ou None.
        """
        if not pm or not pm.process_handle:
            return None

        try:
            module = pymem.process.module_from_name(pm.process_handle, module_name)
            if not module:
                return None

            regex_pattern = cls.aob_to_regex(aob_str)
            return pymem.pattern.pattern_scan_module(pm.process_handle, module, regex_pattern)
        except ValueError:
            raise
        except Exception as e:
            print(f"Erro no AOB Scan: {e}")
            return None

    @classmethod
    def scan_process_aob(
        cls,
        pm: pymem.Pymem,
        aob_str: str,
        executable_only: bool = True,
        max_results: int = 1,
    ) -> List[int]:
        """
        Varre todas as regioes de memoria comitadas do espaco de usuario via VirtualQueryEx
        procurando a assinatura AOB com wildcards reais.
        """
        if not pm or not pm.process_handle or max_results <= 0:
            return []

        # Valida assinatura antes de iniciar a varredura
        cls.aob_to_regex(aob_str)

        allowed_protect = PAGE_EXECUTE_READ | PAGE_EXECUTE_READWRITE | PAGE_EXECUTE_WRITECOPY
        if not executable_only:
            allowed_protect |= PAGE_READONLY | PAGE_READWRITE

        results: List[int] = []
        current_addr = 0x10000
        max_addr = 0x7FFFFFFFFFFF

        mbi = pymem.ressources.structure.MEMORY_BASIC_INFORMATION()
        mbi_size = ctypes.sizeof(mbi)

        while current_addr < max_addr and len(results) < max_results:
            success = pymem.ressources.kernel32.VirtualQueryEx(
                pm.process_handle,
                ctypes.c_void_p(current_addr),
                ctypes.byref(mbi),
                mbi_size,
            )
            if not success:
                break

            region_size = int(mbi.RegionSize)
            if region_size <= 0:
                break

            base_addr = int(mbi.BaseAddress) if mbi.BaseAddress else 0
            protect = int(mbi.Protect)

            if (
                int(mbi.State) == MEM_COMMIT
                and not (protect & PAGE_GUARD)
                and protect != PAGE_NOACCESS
                and (protect & allowed_protect)
            ):
                try:
                    region_bytes = pm.read_bytes(base_addr, region_size)
                    remaining = max_results - len(results)
                    hits = cls.find_in_buffer(
                        region_bytes,
                        aob_str,
                        base_address=base_addr,
                        max_results=remaining,
                    )
                    results.extend(hits)
                except Exception:
                    pass

            current_addr = base_addr + region_size

        return results
