-- 2-BIT LEFT SHIFT + PARALLEL FAST-LOAD REGISTER 16 BIT
library ieee;
use ieee.std_logic_1164.all;
use ieee.numeric_std.all;

entity srl_Lshift_register_16_bit is
	port (
		D_srl2    : in  std_logic_vector(1 downto 0);
		D_fast    : in  std_logic_vector(15 downto 0);
		load_fast : in  std_logic;
		en        : in  std_logic;
		clk       : in  std_logic;
		Q         : out std_logic_vector(15 downto 0)
	);
end srl_Lshift_register_16_bit;

architecture rtl of srl_Lshift_register_16_bit is
	signal shift_reg : std_logic_vector(15 downto 0) := (others => '0');
begin
	process (clk)
	begin
		if rising_edge(clk) then
			if (en = '1') then
				if (load_fast = '1') then
					shift_reg <= D_fast;
				else
					shift_reg <= shift_reg(13 downto 0) & D_srl2;
				end if;
			end if;
		end if;
	end process;

	Q <= shift_reg;
end rtl;