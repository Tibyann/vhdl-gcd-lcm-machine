-- FSM TOP OF GCD & LCM (4-State Zero-Overhead Parallel)
-- PHASE_1: GCD(A,B), GCD(B,C), GCD(C,A) secara paralel
-- PHASE_2: GCD(A,B,C), A/GCD(A,B), B/GCD(B,C), C/GCD(C,A) secara paralel -> langsung kunci GCD & LCM 48-bit
library IEEE;
use ieee.std_logic_1164.all;
use ieee.numeric_std.all;

entity fsm_top_gcd_lcm is
	port (
		start, clk, busy_GCD_1, busy_GCD_2, busy_GCD_3 : in std_logic;
		busy_div_1, busy_div_2, busy_div_3, one_is_zero : in std_logic;
		en_in, en_GCD_ABC, en_LCM_ABC : out std_logic;
		start_GCD_1, start_GCD_2, start_GCD_3 : out std_logic;
		start_div_1, start_div_2, start_div_3 : out std_logic;
		sel_phase2, sel_LCM_zero, en_cycle, rst_cycle, busy, done : out std_logic
	);
end fsm_top_gcd_lcm;

architecture behavioral of fsm_top_gcd_lcm is
	type state_type is (IDLE, PHASE_1, PHASE_2, FINISH);
	signal current_state, next_state : state_type := IDLE;
begin
	process (clk)
	begin
		if rising_edge(clk) then
			current_state <= next_state;
		end if;
	end process;

	process (start, busy_GCD_1, busy_GCD_2, busy_GCD_3, busy_div_1, busy_div_2, busy_div_3, one_is_zero, current_state)
	begin
		-- Default nilai aman (anti-latch)
		en_in        <= '0';
		en_GCD_ABC   <= '0';
		en_LCM_ABC   <= '0';
		start_GCD_1  <= '0';
		start_GCD_2  <= '0';
		start_GCD_3  <= '0';
		start_div_1  <= '0';
		start_div_2  <= '0';
		start_div_3  <= '0';
		sel_phase2   <= '0';
		sel_LCM_zero <= '0';
		en_cycle     <= '0';
		rst_cycle    <= '0';
		busy         <= '1';
		done         <= '0';

		case current_state is
			when IDLE =>
				busy <= '0';
				if (start = '1') then
					en_in       <= '1';
					rst_cycle   <= '1';
					start_GCD_1 <= '1';
					start_GCD_2 <= '1';
					start_GCD_3 <= '1';
					next_state  <= PHASE_1;
				else
					next_state  <= IDLE;
				end if;

			when PHASE_1 =>
				en_cycle <= '1';
				if ((busy_GCD_1 OR busy_GCD_2 OR busy_GCD_3) = '1') then
					next_state <= PHASE_1;
				else
					-- Begitu semua GCD Phase 1 selesai, langsung picu Phase 2 tanpa jeda LOAD_2
					sel_phase2  <= '1';
					start_GCD_3 <= '1';
					if (one_is_zero = '0') then
						start_div_1 <= '1';
						start_div_2 <= '1';
						start_div_3 <= '1';
					end if;
					next_state <= PHASE_2;
				end if;

			when PHASE_2 =>
				sel_phase2 <= '1';
				en_cycle   <= '1';
				if ((busy_GCD_3 OR busy_div_1 OR busy_div_2 OR busy_div_3) = '1') then
					next_state <= PHASE_2;
				else
					-- Begitu Phase 2 selesai, pohon multiplier kombinasional langsung dikunci ke output
					en_GCD_ABC   <= '1';
					en_LCM_ABC   <= '1';
					sel_LCM_zero <= one_is_zero;
					next_state   <= FINISH;
				end if;

			when FINISH =>
				busy <= '0';
				done <= '1';
				if (start = '1') then
					en_in       <= '1';
					rst_cycle   <= '1';
					start_GCD_1 <= '1';
					start_GCD_2 <= '1';
					start_GCD_3 <= '1';
					next_state  <= PHASE_1;
				else
					next_state  <= FINISH;
				end if;
		end case;
	end process;
end behavioral;