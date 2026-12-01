-- PARALLEL BARREL LEFT SHIFT REGISTER 16 BIT (1-Cycle Shift)
library ieee;
use ieee.std_logic_1164.all;
use ieee.numeric_std.all;

entity prl_Lshift_register_16_bit is
	port (
		D         : in  std_logic_vector(15 downto 0);
		en        : in  std_logic;
		shift_amt : in  std_logic_vector(3 downto 0);
		clk       : in  std_logic;
		Q         : out std_logic_vector(15 downto 0)
	);
end prl_Lshift_register_16_bit;

architecture rtl of prl_Lshift_register_16_bit is
	signal shift_reg : std_logic_vector(15 downto 0) := (others => '0');
begin
	process (clk)
	begin
		if rising_edge(clk) then
			if (en = '1') then
				shift_reg <= std_logic_vector(shift_left(unsigned(D), to_integer(unsigned(shift_amt))));
			end if;
		end if;
	end process;

	Q <= shift_reg;
end rtl;