-- FSM STORING DIVISION (Radix-4 + 1-Cycle Fast-Bypass)
library IEEE;
use ieee.std_logic_1164.all;
use ieee.numeric_std.all;

entity fsm_storing_division is
	port (
		start, clk, last, fast_hit : in  std_logic;
		en_A, load_A, en_B, en_D, load_fast, en_count, rst_count, busy : out std_logic
	);
end fsm_storing_division;

architecture behavioral of fsm_storing_division is
	type state_type is (IDLE, COUNT);
	signal current_state, next_state : state_type := IDLE;
begin
	process (clk)
	begin
		if rising_edge(clk) then
			current_state <= next_state;
		end if;
	end process;

	process (start, last, fast_hit, current_state)
	begin
		case current_state is
			when IDLE =>
				load_A    <= '1';
				busy      <= '0';
				en_D      <= '0';
				load_fast <= '0';
				en_count  <= '0';
				rst_count <= '1';

				if (start = '1') then
					en_A       <= '1';
					en_B       <= '1';
					next_state <= COUNT;
				else
					en_A       <= '0';
					en_B       <= '0';
					next_state <= IDLE;
				end if;

			when COUNT =>
				load_A    <= '0';
				busy      <= '1';
				en_B      <= '0';
				en_D      <= '1';
				rst_count <= '0';

				if (fast_hit = '1') then
					load_fast  <= '1';
					en_A       <= '0';
					en_count   <= '0';
					next_state <= IDLE;
				elsif (last = '1') then
					load_fast  <= '0';
					en_A       <= '1';
					en_count   <= '0';
					next_state <= IDLE;
				else
					load_fast  <= '0';
					en_A       <= '1';
					en_count   <= '1';
					next_state <= COUNT;
				end if;
		end case;
	end process;
end behavioral;